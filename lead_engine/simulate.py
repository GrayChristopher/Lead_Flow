"""Replay a day of inbound leads and report speed-to-lead, SLA, and load."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta

from lead_engine.io_utils import parse_datetime
from lead_engine.routing import (
    is_within_working_hours,
    load_reps,
    next_working_moment,
    route_leads,
    sla_status,
)


def simulate_inbound_day(
    leads: list[dict],
    accounts_by_id: dict[str, dict],
    routing_config: dict,
) -> dict:
    dated = []
    for lead in leads:
        created = parse_datetime(lead.get("created_at", ""))
        if created is None:
            continue
        dated.append((created, lead))
    dated.sort(key=lambda item: (item[0], item[1].get("lead_id", "")))

    # Route in arrival order by temporarily scoring stage priority as arrival order.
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

    events = []
    speed_values = []
    breaches = 0
    considered = 0
    load = defaultdict(int)

    for created, lead in dated:
        row = routed_by_id.get(lead.get("lead_id", ""), {})
        owner = row.get("assigned_owner", "")
        stage = row.get("lifecycle_stage", lead.get("lifecycle_stage", "Raw"))
        assigned_at = created
        wait_reason = "assigned immediately"
        if owner and owner in reps:
            rep = reps[owner]
            if not is_within_working_hours(rep, created):
                assigned_at = next_working_moment(rep, created)
                wait_reason = f"held until {owner} working hours in {rep.timezone}"
            load[owner] += 1
        elif row.get("assigned_queue"):
            wait_reason = f"queued to {row.get('assigned_queue')}"

        speed_minutes = max((assigned_at - created).total_seconds() / 60.0, 0.0)
        sla = sla_status(stage, lead.get("created_at", ""), assigned_at, sla_hours)
        if stage in {"SAL", "MQA", "MQL"}:
            considered += 1
            speed_values.append(speed_minutes)
            limit = sla_hours.get(stage)
            if limit not in (None, "", "null"):
                deadline = created + timedelta(hours=float(limit))
                if assigned_at > deadline:
                    breaches += 1
                    sla["sla_status"] = "breached"
        events.append(
            {
                "lead_id": lead.get("lead_id", ""),
                "created_at": lead.get("created_at", ""),
                "assigned_at": assigned_at.isoformat(),
                "assigned_owner": owner,
                "assigned_queue": row.get("assigned_queue", ""),
                "lifecycle_stage": stage,
                "speed_to_lead_minutes": round(speed_minutes, 2),
                "sla_status": sla.get("sla_status", "n/a"),
                "wait_reason": wait_reason,
                "routing_rule": row.get("routing_rule", ""),
            }
        )

    avg_speed = sum(speed_values) / len(speed_values) if speed_values else 0.0
    loads = dict(sorted(load.items()))
    values = list(loads.values())
    imbalance = (max(values) - min(values)) if values else 0
    return {
        "synthetic": True,
        "disclaimer": "Synthetic inbound-day simulation. Not real speed-to-lead results.",
        "inbound_leads": len(events),
        "sales_ready_leads": considered,
        "avg_speed_to_lead_minutes": round(avg_speed, 2),
        "sla_breach_rate": round((breaches / considered) if considered else 0.0, 4),
        "sla_breaches": breaches,
        "load_by_rep": loads,
        "load_imbalance": imbalance,
        "events": events,
    }


def render_simulation_text(result: dict) -> str:
    lines = [
        "INBOUND DAY SIMULATION",
        result["disclaimer"],
        f"Inbound leads: {result['inbound_leads']}",
        f"Sales-ready leads: {result['sales_ready_leads']}",
        f"Average speed-to-lead (minutes): {result['avg_speed_to_lead_minutes']}",
        f"SLA breach rate: {result['sla_breach_rate']}",
        f"Load imbalance (max-min): {result['load_imbalance']}",
        "",
        "Load by rep",
    ]
    for name, count in result["load_by_rep"].items():
        lines.append(f"  {name}: {count}")
    lines.append("")
    return "\n".join(lines)
