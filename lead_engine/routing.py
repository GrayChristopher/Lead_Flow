"""Capacity-aware routing with account ownership, territory hierarchy, and SLAs.

Decision order:
1. Data-quality review
2. Raw to nurture, unless a named account or account owner exists
3. Named-account override
4. Account owner when the lead matched an owned account (LeanData style)
5. Territory hierarchy: region + segment, then region only
6. Round-robin in the pod, honoring capacity, availability, and working hours
7. Fallback queue

SLA breaches can re-route to the next eligible owner. Every decision keeps a trace.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from lead_engine.io_utils import known, parse_bool, parse_datetime

STAGE_RANK = {"SAL": 0, "MQA": 1, "MQL": 2, "Raw": 3}
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


@dataclass
class Rep:
    """A sales owner with capacity, availability, and working hours."""
    name: str
    timezone: str = "UTC"
    capacity: int = 8
    available: bool = True
    ooo: bool = False
    work_start: str = "09:00"
    work_end: str = "17:00"
    work_days: list[str] = field(default_factory=lambda: ["Mon", "Tue", "Wed", "Thu", "Fri"])
    load: int = 0

    def remaining(self) -> int:
        return max(self.capacity - self.load, 0)


class RoundRobin:
    """Backward-compatible helper used by unit tests."""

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
    """Compute snapshot SLA status from stage, created_at, and as_of."""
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


def _parse_hhmm(value: str) -> time:
    hour, minute = value.split(":")
    return time(int(hour), int(minute))


def is_within_working_hours(rep: Rep, when: datetime) -> bool:
    """Return True when the timestamp falls in the rep working window."""
    local = when.astimezone(ZoneInfo(rep.timezone))
    if WEEKDAYS[local.weekday()] not in rep.work_days:
        return False
    start = _parse_hhmm(rep.work_start)
    end = _parse_hhmm(rep.work_end)
    current = local.time()
    return start <= current < end


def next_working_moment(rep: Rep, when: datetime) -> datetime:
    """Return the next working timestamp for a rep."""
    cursor = when
    for _ in range(24 * 14):
        if is_within_working_hours(rep, cursor):
            return cursor
        cursor = cursor + timedelta(minutes=30)
    return when


def load_reps(routing_config: dict) -> dict[str, Rep]:
    """Load the rep roster from routing config."""
    reps: dict[str, Rep] = {}
    roster = routing_config.get("reps", {})
    if isinstance(roster, list):
        items = {item["name"]: item for item in roster if item.get("name")}
    else:
        items = roster
    for name, spec in items.items():
        available = parse_bool(spec.get("available", True))
        ooo = parse_bool(spec.get("ooo", False))
        reps[name] = Rep(
            name=name,
            timezone=spec.get("timezone", "UTC"),
            capacity=int(spec.get("capacity", 8)),
            available=True if available is None else available,
            ooo=False if ooo is None else ooo,
            work_start=str(spec.get("work_start", "09:00")),
            work_end=str(spec.get("work_end", "17:00")),
            work_days=list(spec.get("work_days", ["Mon", "Tue", "Wed", "Thu", "Fri"])),
        )
    for pod in routing_config.get("pods", {}).values():
        for owner in pod.get("owners", []):
            name = owner.get("name", "")
            if name and name not in reps:
                reps[name] = Rep(name=name, capacity=int(owner.get("capacity", 8)))
            elif name:
                reps[name].capacity = int(owner.get("capacity", reps[name].capacity))
    for named in routing_config.get("named_accounts", []):
        owner = named.get("owner", "")
        if owner and owner not in reps:
            reps[owner] = Rep(name=owner, capacity=12)
    return reps


def find_territory(lead: dict, account: dict | None, territories: list[dict]) -> tuple[dict | None, str]:
    """Find the territory using region and segment hierarchy."""
    region = known(lead.get("region", "")) or (known(account.get("region", "")) if account else "")
    segment = known(lead.get("segment", "")) or (known(account.get("segment", "")) if account else "")
    if region and segment:
        for territory in territories:
            regions = territory.get("regions") or ([territory["region"]] if territory.get("region") else [])
            segments = territory.get("segments") or (
                [territory["segment"]] if territory.get("segment") else []
            )
            if region in regions and segment in segments:
                return territory, "region_segment"
    if region:
        for territory in territories:
            regions = territory.get("regions") or ([territory["region"]] if territory.get("region") else [])
            segments = territory.get("segments") or (
                [territory["segment"]] if territory.get("segment") else []
            )
            if region in regions and not segments:
                return territory, "region_only"
    return None, "none"


def _eligible(rep: Rep | None, when: datetime, require_hours: bool) -> tuple[bool, str]:
    if rep is None:
        return False, "owner is not on the roster"
    if rep.ooo or not rep.available:
        return False, f"{rep.name} is unavailable"
    if rep.remaining() <= 0:
        return False, f"{rep.name} is at capacity ({rep.load}/{rep.capacity})"
    if require_hours and not is_within_working_hours(rep, when):
        return False, f"{rep.name} is outside working hours in {rep.timezone}"
    return True, f"{rep.name} is eligible ({rep.load}/{rep.capacity})"


def _assign_rep(rep: Rep) -> None:
    rep.load += 1


def _pick_from_pod(
    pod_name: str,
    routing_config: dict,
    reps: dict[str, Rep],
    indexes: dict[str, int],
    when: datetime,
    require_hours: bool,
    exclude: str = "",
) -> tuple[str | None, list[str]]:
    trail: list[str] = []
    owners = routing_config.get("pods", {}).get(pod_name, {}).get("owners", [])
    if not owners:
        return None, [f"pod {pod_name} has no owners"]
    start = indexes.get(pod_name, 0)
    for offset in range(len(owners)):
        idx = (start + offset) % len(owners)
        name = owners[idx].get("name", "")
        if exclude and name == exclude:
            trail.append(f"skipped {name}: excluded from re-route")
            continue
        ok, reason = _eligible(reps.get(name), when, require_hours)
        trail.append(reason)
        if ok:
            indexes[pod_name] = (idx + 1) % len(owners)
            _assign_rep(reps[name])
            trail.append(f"round-robin selected {name} ({reps[name].load}/{reps[name].capacity})")
            return name, trail
    return None, trail


def route_leads(
    leads: list[dict],
    accounts_by_id: dict[str, dict],
    routing_config: dict,
    as_of: datetime,
    require_working_hours: bool = False,
    preserve_input_order: bool = False,
) -> list[dict]:
    """Assign owners or queues and return an audit trail for each lead."""
    named = {
        item["account_id"]: item
        for item in routing_config.get("named_accounts", [])
        if item.get("account_id")
    }
    reps = load_reps(routing_config)
    indexes: dict[str, int] = {}
    fallback = routing_config.get("fallback_queue", "Unassigned / RevOps Review")
    review = routing_config.get("review_queue", "Data Quality Review")
    nurture = routing_config.get("nurture_queue", "Nurture")
    sla_hours = routing_config.get("sla_hours", {})
    reroute_on_breach = bool(routing_config.get("reroute_on_sla_breach", True))

    if preserve_input_order:
        ordered = list(leads)
    else:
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
        trail: list[str] = []
        account = accounts_by_id.get(lead.get("account_id", ""))
        sla = sla_status(
            lead.get("lifecycle_stage", "Raw"), lead.get("created_at", ""), as_of, sla_hours
        )
        owner = ""
        queue = ""
        rule = ""
        original_owner = ""

        if lead.get("dq_status") == "review":
            queue = review
            rule = "data_quality_review"
            trail.append("DQ review: " + "; ".join(lead.get("dq_issues") or ["review required"]))
        else:
            named_item = named.get(lead.get("account_id", ""))
            account_owner = known(account.get("owner", "")) if account else ""
            is_raw = lead.get("lifecycle_stage") == "Raw"

            if is_raw and not named_item and not account_owner:
                queue = nurture
                rule = "nurture"
                trail.append("Raw stage with no named account or account owner; sent to nurture")
            elif named_item:
                candidate = named_item.get("owner", "")
                trail.append(
                    f"named-account override for {lead.get('account_id')}: {candidate} "
                    f"({named_item.get('reason', 'named account')})"
                )
                ok, reason = _eligible(reps.get(candidate), as_of, require_working_hours)
                trail.append(reason)
                if ok:
                    owner = candidate
                    rule = "named_account"
                    _assign_rep(reps[candidate])
                else:
                    queue = fallback
                    rule = "fallback"
                    trail.append("named owner unavailable; fallback queue")
            elif account_owner:
                trail.append(
                    f"account-based routing: matched account {lead.get('account_id')} "
                    f"owned by {account_owner}"
                )
                ok, reason = _eligible(reps.get(account_owner), as_of, require_working_hours)
                trail.append(reason)
                if ok:
                    owner = account_owner
                    rule = "account_owner"
                    _assign_rep(reps[account_owner])
                else:
                    trail.append("account owner unavailable; falling through to territory")
                    owner, queue, rule, extra = _territory_assign(
                        lead,
                        account,
                        routing_config,
                        reps,
                        indexes,
                        as_of,
                        require_working_hours,
                        fallback,
                    )
                    trail.extend(extra)
            else:
                owner, queue, rule, extra = _territory_assign(
                    lead,
                    account,
                    routing_config,
                    reps,
                    indexes,
                    as_of,
                    require_working_hours,
                    fallback,
                )
                trail.extend(extra)

        original_owner = owner
        if (
            reroute_on_breach
            and owner
            and sla.get("sla_status") == "breached"
            and rule in {"account_owner", "round_robin"}
        ):
            territory, _level = find_territory(lead, account, routing_config.get("territories", []))
            pod_name = territory.get("pod", "") if territory else ""
            trail.append(f"SLA breached for {lead.get('lifecycle_stage')}; attempting re-route")
            if pod_name:
                replacement, extra = _pick_from_pod(
                    pod_name,
                    routing_config,
                    reps,
                    indexes,
                    as_of,
                    require_working_hours,
                    exclude=owner,
                )
                trail.extend(extra)
                if replacement:
                    reps[owner].load = max(reps[owner].load - 1, 0)
                    owner = replacement
                    rule = "sla_reroute"
                    trail.append(f"re-routed from {original_owner} to {replacement} after SLA breach")
                else:
                    trail.append("no alternate owner available; original assignment kept")
            else:
                trail.append("no territory pod available for SLA re-route; original assignment kept")

        routed.append(
            {
                **lead,
                "assigned_owner": owner,
                "assigned_queue": queue if not owner else "",
                "routing_rule": rule,
                "routing_audit": " | ".join(trail),
                "routing_trace": trail,
                "original_owner": original_owner,
                **sla,
            }
        )

    routed.sort(key=lambda row: row.get("lead_id", ""))
    return routed


def _territory_assign(
    lead: dict,
    account: dict | None,
    routing_config: dict,
    reps: dict[str, Rep],
    indexes: dict[str, int],
    as_of: datetime,
    require_working_hours: bool,
    fallback: str,
) -> tuple[str, str, str, list[str]]:
    trail: list[str] = []
    territory, level = find_territory(lead, account, routing_config.get("territories", []))
    if territory is None:
        region = known(lead.get("region", "")) or "unknown"
        segment = known(lead.get("segment", "")) or "unknown"
        trail.append(f"no territory for region={region}, segment={segment}; fallback queue")
        return "", fallback, "fallback", trail
    pod_name = territory.get("pod", "")
    trail.append(
        f"territory hierarchy matched {territory.get('name')} at {level}; pod {pod_name}"
    )
    chosen, extra = _pick_from_pod(
        pod_name, routing_config, reps, indexes, as_of, require_working_hours
    )
    trail.extend(extra)
    if chosen:
        return chosen, "", "round_robin", trail
    trail.append("capacity, availability, or hours exhausted; fallback queue")
    return "", fallback, "fallback", trail
