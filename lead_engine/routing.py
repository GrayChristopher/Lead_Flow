"""Territory, named-account, round-robin, SLA, and fallback routing.

Every decision returns an audit trail: which rule fired and why.
"""

from __future__ import annotations

from datetime import datetime

from lead_engine.io_utils import known, parse_datetime


STAGE_RANK = {"SAL": 0, "MQA": 1, "MQL": 2, "Raw": 3}


class RoundRobin:
    def __init__(self, owners: list[dict]):
        self.owners = owners
        self.index = 0
        self.load = {owner["name"]: 0 for owner in owners}

    def assign(self) -> tuple[str | None, str]:
        if not self.owners:
            return None, "pod has no owners"
        for _ in range(len(self.owners)):
            owner = self.owners[self.index % len(self.owners)]
            self.index += 1
            name = owner["name"]
            capacity = int(owner.get("capacity", 0))
            if self.load[name] < capacity:
                self.load[name] += 1
                return name, f"round-robin selected {name} ({self.load[name]}/{capacity})"
        return None, "all owners in pod are at capacity"


def sla_status(stage: str, created_at: str, as_of: datetime, sla_hours: dict) -> dict:
    hours = sla_hours.get(stage)
    if hours in (None, "", "null"):
        return {
            "sla_hours": "",
            "sla_status": "n/a",
            "hours_open": "",
            "sla_reason": f"{stage} has no sales SLA",
        }
    created = parse_datetime(created_at)
    if created is None:
        return {
            "sla_hours": hours,
            "sla_status": "unknown",
            "hours_open": "",
            "sla_reason": "created_at unknown; SLA clock not started",
        }
    open_hours = max((as_of - created).total_seconds() / 3600.0, 0.0)
    limit = float(hours)
    if open_hours > limit:
        status = "breached"
    elif open_hours > 0.75 * limit:
        status = "at_risk"
    else:
        status = "on_track"
    return {
        "sla_hours": limit,
        "sla_status": status,
        "hours_open": round(open_hours, 2),
        "sla_reason": f"{round(open_hours, 2)}h open vs {limit}h SLA for {stage}",
    }


def find_territory(lead: dict, account: dict | None, territories: list[dict]) -> dict | None:
    region = known(lead.get("region", "")) or (known(account.get("region", "")) if account else "")
    segment = known(lead.get("segment", "")) or (known(account.get("segment", "")) if account else "")
    if not region or not segment:
        return None
    for territory in territories:
        regions = territory.get("regions", [])
        segments = territory.get("segments", [])
        if region in regions and segment in segments:
            return territory
    return None


def route_leads(
    leads: list[dict],
    accounts_by_id: dict[str, dict],
    routing_config: dict,
    as_of: datetime,
) -> list[dict]:
    named = {
        item["account_id"]: item
        for item in routing_config.get("named_accounts", [])
        if item.get("account_id")
    }
    pods = {
        name: RoundRobin(spec.get("owners", []))
        for name, spec in routing_config.get("pods", {}).items()
    }
    fallback = routing_config.get("fallback_queue", "Unassigned / RevOps Review")
    review = routing_config.get("review_queue", "Data Quality Review")
    nurture = routing_config.get("nurture_queue", "Nurture")
    sla_hours = routing_config.get("sla_hours", {})

    ordered = sorted(
        leads,
        key=lambda row: (
            STAGE_RANK.get(row.get("lifecycle_stage", "Raw"), 9),
            -float(row.get("person_score", 0) or 0),
            row.get("lead_id", ""),
        ),
    )

    routed = []
    for lead in ordered:
        trail = []
        account = accounts_by_id.get(lead.get("account_id", ""))
        sla = sla_status(lead.get("lifecycle_stage", "Raw"), lead.get("created_at", ""), as_of, sla_hours)
        owner = ""
        queue = ""
        rule = ""

        if lead.get("dq_status") == "review":
            queue = review
            rule = "data_quality_review"
            trail.append("DQ review: " + "; ".join(lead.get("dq_issues") or ["review required"]))
        elif lead.get("lifecycle_stage") == "Raw" and lead.get("account_id") not in named:
            queue = nurture
            rule = "nurture"
            trail.append("Raw stage with no named-account override; sent to nurture")
        elif lead.get("account_id") in named:
            override = named[lead["account_id"]]
            owner = override.get("owner", "")
            rule = "named_account"
            trail.append(
                f"named-account override for {lead['account_id']}: {owner} "
                f"({override.get('reason', 'named account')})"
            )
        else:
            territory = find_territory(lead, account, routing_config.get("territories", []))
            if territory is None:
                queue = fallback
                rule = "fallback"
                region = known(lead.get("region", "")) or "unknown"
                segment = known(lead.get("segment", "")) or "unknown"
                trail.append(
                    f"no territory for region={region}, segment={segment}; fallback queue"
                )
            else:
                pod_name = territory.get("pod", "")
                trail.append(
                    f"territory {territory.get('name')} matched region/segment; pod {pod_name}"
                )
                picker = pods.get(pod_name)
                if picker is None:
                    queue = fallback
                    rule = "fallback"
                    trail.append(f"pod {pod_name} is not configured; fallback queue")
                else:
                    chosen, detail = picker.assign()
                    trail.append(detail)
                    if chosen:
                        owner = chosen
                        rule = "round_robin"
                    else:
                        queue = fallback
                        rule = "fallback"
                        trail.append("capacity exhausted; fallback queue")

        routed.append(
            {
                **lead,
                "assigned_owner": owner,
                "assigned_queue": queue if not owner else "",
                "routing_rule": rule,
                "routing_audit": " | ".join(trail),
                **sla,
            }
        )

    routed.sort(key=lambda row: row.get("lead_id", ""))
    return routed
