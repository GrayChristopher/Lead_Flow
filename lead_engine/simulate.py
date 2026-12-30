"""Replay a day of inbound leads and report speed-to-lead, SLA, and load."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta

from lead_engine.io_utils import parse_datetime
from lead_engine.routing import (
    find_territory,
    is_within_working_hours,
    load_reps,
    next_working_moment,
    route_leads,
)


def _median(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def _pct(part: int, whole: int) -> float:
    if whole <= 0:
        return 0.0
    return round(part / whole * 100.0, 1)


def _pod_alternates(owner: str, lead: dict, accounts_by_id: dict, routing_config: dict) -> list[str]:
    account = accounts_by_id.get(lead.get("account_id", ""))
    territory, _level = find_territory(lead, account, routing_config.get("territories", []))
    if not territory:
        return []
    owners = routing_config.get("pods", {}).get(territory.get("pod", ""), {}).get("owners", [])
    return [item.get("name", "") for item in owners if item.get("name") and item.get("name") != owner]


def simulate_inbound_day(
    leads: list[dict],
    accounts_by_id: dict[str, dict],
    routing_config: dict,
) -> dict:
    """Replay inbound leads and report speed-to-lead, SLA, and load."""
    dated = []
    for lead in leads:
        created = parse_datetime(lead.get("created_at", ""))
        if created is None:
            continue
        dated.append((created, lead))
    dated.sort(key=lambda item: (item[0], item[1].get("lead_id", "")))

    arrival_leads = [lead for _created, lead in dated]
    as_of = dated[-1][0] if dated else datetime.now()
    routed = route_leads(
        arrival_leads,
        accounts_by_id,
        routing_config,
        as_of,
        require_working_hours=False,
        preserve_input_order=True,
    )
    routed_by_id = {row["lead_id"]: row for row in routed}
    reps = load_reps(routing_config)
    sla_hours = routing_config.get("sla_hours", {})
    follow_the_sun = bool(routing_config.get("follow_the_sun", True))

    events = []
    speed_values: list[float] = []
    considered = 0
    on_track = 0
    at_risk = 0
    breaches = 0
    rescued = 0
    follow_sun = 0
    load = defaultdict(int)

    for created, lead in dated:
        row = routed_by_id.get(lead.get("lead_id", ""), {})
        owner = row.get("assigned_owner", "")
        original_owner = owner
        stage = row.get("lifecycle_stage", lead.get("lifecycle_stage", "Raw"))
        assigned_at = created + timedelta(minutes=5)
        wait_reason = "assigned in working hours after a 5 minute routing delay"
        rescued_flag = False
        follow_flag = False

        if owner and owner in reps:
            rep = reps[owner]
            if not is_within_working_hours(rep, created):
                wait_until = next_working_moment(rep, created)
                wait_minutes = max((wait_until - created).total_seconds() / 60.0, 0.0)
                limit = sla_hours.get(stage)
                would_miss = (
                    stage in {"SAL", "MQA", "MQL"}
                    and limit not in (None, "", "null")
                    and wait_minutes > 0.75 * float(limit) * 60.0
                )
                alternate = ""
                if follow_the_sun or would_miss:
                    for name in _pod_alternates(owner, lead, accounts_by_id, routing_config):
                        candidate = reps.get(name)
                        if (
                            candidate
                            and candidate.available
                            and not candidate.ooo
                            and is_within_working_hours(candidate, created)
                        ):
                            alternate = name
                            break
                if alternate and would_miss:
                    owner = alternate
                    assigned_at = created + timedelta(minutes=5)
                    wait_reason = (
                        f"SLA rescue: {original_owner} outside hours and would miss SLA, "
                        f"re-routed to {owner}"
                    )
                    rescued_flag = True
                    rescued += 1
                elif alternate:
                    owner = alternate
                    assigned_at = created + timedelta(minutes=5)
                    wait_reason = f"follow-the-sun: {original_owner} outside hours, assigned to {owner}"
                    follow_flag = True
                    follow_sun += 1
                else:
                    assigned_at = wait_until
                    wait_reason = f"held until {owner} working hours in {rep.timezone}"
            load[owner] += 1
        elif row.get("assigned_queue"):
            wait_reason = f"queued to {row.get('assigned_queue')}"
            assigned_at = created

        speed_minutes = max((assigned_at - created).total_seconds() / 60.0, 0.0)
        sla_state = "n/a"
        if stage in {"SAL", "MQA", "MQL"}:
            considered += 1
            limit = sla_hours.get(stage)
            if limit not in (None, "", "null"):
                limit_minutes = float(limit) * 60.0
                if speed_minutes > limit_minutes:
                    alternate = ""
                    for name in _pod_alternates(original_owner or owner, lead, accounts_by_id, routing_config):
                        candidate = reps.get(name)
                        if (
                            candidate
                            and candidate.available
                            and not candidate.ooo
                            and is_within_working_hours(candidate, created)
                        ):
                            alternate = name
                            break
                    if alternate:
                        owner = alternate
                        assigned_at = created + timedelta(minutes=5)
                        speed_minutes = 5.0
                        wait_reason = (
                            f"SLA rescue: {original_owner or 'unassigned'} would miss SLA, "
                            f"re-routed to {owner}"
                        )
                        rescued_flag = True
                        rescued += 1
                        sla_state = "on_track"
                    else:
                        sla_state = "breached"
                elif speed_minutes >= 0.75 * limit_minutes:
                    sla_state = "at_risk"
                else:
                    sla_state = "on_track"
            speed_values.append(speed_minutes)
            if sla_state == "on_track":
                on_track += 1
            elif sla_state == "at_risk":
                at_risk += 1
            elif sla_state == "breached":
                breaches += 1

        events.append(
            {
                "lead_id": lead.get("lead_id", ""),
                "created_at": lead.get("created_at", ""),
                "assigned_at": assigned_at.isoformat(),
                "assigned_owner": owner,
                "assigned_queue": row.get("assigned_queue", ""),
                "lifecycle_stage": stage,
                "speed_to_lead_minutes": round(speed_minutes, 0),
                "sla_status": sla_state,
                "wait_reason": wait_reason,
                "routing_rule": row.get("routing_rule", ""),
                "rescued": rescued_flag,
                "follow_the_sun": follow_flag,
            }
        )

    loads = dict(sorted(load.items()))
    values = list(loads.values())
    imbalance = (max(values) - min(values)) if values else 0
    return {
        "synthetic": True,
        "disclaimer": "Synthetic inbound-day simulation. Not real speed-to-lead results.",
        "clock": "inbound_speed_to_lead",
        "clock_label": "Inbound-day speed-to-lead SLA: minutes from arrival to assignment",
        "inbound_leads": len(events),
        "sales_ready_leads": considered,
        "avg_speed_to_lead_minutes": round(sum(speed_values) / len(speed_values), 0) if speed_values else 0,
        "median_speed_to_lead_minutes": round(_median(speed_values), 0),
        "sla_attainment_pct": _pct(on_track + at_risk, considered),
        "sla_on_track_pct": _pct(on_track, considered),
        "sla_at_risk_pct": _pct(at_risk, considered),
        "sla_breach_rate_pct": _pct(breaches, considered),
        "sla_breaches": breaches,
        "sla_rescued": rescued,
        "follow_the_sun_assignments": follow_sun,
        "load_by_rep": loads,
        "load_imbalance": imbalance,
        "events": events,
    }


def render_simulation_text(result: dict) -> str:
    """Render the inbound-day simulation as plain text."""
    lines = [
        "INBOUND DAY SIMULATION",
        result["disclaimer"],
        result.get("clock_label", "Inbound-day speed-to-lead SLA"),
        "This clock is not the snapshot SLA chart. Snapshot SLA measures hours open at as_of.",
        f"Inbound leads: {result['inbound_leads']}",
        f"Sales-ready leads: {result['sales_ready_leads']}",
        f"Median speed-to-lead: {int(result['median_speed_to_lead_minutes'])} min",
        f"Average speed-to-lead: {int(result['avg_speed_to_lead_minutes'])} min",
        f"SLA attainment: {result['sla_attainment_pct']}%",
        f"SLA at risk: {result['sla_at_risk_pct']}%",
        f"SLA breach rate: {result['sla_breach_rate_pct']}%",
        f"SLA rescues: {result['sla_rescued']}",
        f"Follow-the-sun assignments: {result['follow_the_sun_assignments']}",
        f"Load imbalance (max-min): {result['load_imbalance']}",
        "",
        "Load by rep",
    ]
    for name, count in result["load_by_rep"].items():
        lines.append(f"  {name}: {count}")
    lines.append("")
    return "\n".join(lines)
