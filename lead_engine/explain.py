"""Per-lead score breakdowns and routing traces."""

from __future__ import annotations


def lead_explanation(lead: dict) -> dict:
    """Build a per-lead score and routing explanation."""
    engagement_rules = []
    for detail in lead.get("engagement_details") or []:
        points = detail.get("decayed_points", detail.get("points", 0.0))
        engagement_rules.append(
            {
                "rule": detail.get("activity_type", "unknown"),
                "activity_id": detail.get("activity_id", ""),
                "points": points,
                "reason": detail.get("reason", ""),
            }
        )
    negative_rules = [
        {"rule": reason, "points": None, "reason": reason}
        for reason in (lead.get("negative_reasons") or [])
    ]
    return {
        "lead_id": lead.get("lead_id", ""),
        "email": lead.get("email", ""),
        "company_name": lead.get("company_name", ""),
        "account_id": lead.get("account_id", ""),
        "match_method": lead.get("match_method", ""),
        "match_detail": lead.get("match_detail", ""),
        "fit_score": lead.get("fit_score", 0),
        "engagement_score": lead.get("engagement_score", 0),
        "negative_score": lead.get("negative_score", 0),
        "person_score": lead.get("person_score", 0),
        "lifecycle_stage": lead.get("lifecycle_stage", ""),
        "stage_reason": lead.get("stage_reason", ""),
        "fit_breakdown": lead.get("fit_breakdown") or [],
        "engagement_breakdown": engagement_rules,
        "engagement_by_type": lead.get("engagement_by_type") or {},
        "negative_breakdown": negative_rules,
        "unknown_fields": lead.get("unknown_fields") or [],
        "dq_status": lead.get("dq_status", ""),
        "dq_issues": lead.get("dq_issues") or [],
        "assigned_owner": lead.get("assigned_owner", ""),
        "assigned_queue": lead.get("assigned_queue", ""),
        "routing_rule": lead.get("routing_rule", ""),
        "routing_trace": lead.get("routing_trace") or [],
        "routing_audit": lead.get("routing_audit", ""),
        "sla_status": lead.get("sla_status", ""),
        "sla_reason": lead.get("sla_reason", ""),
    }


def build_explanations(leads: list[dict]) -> list[dict]:
    """Build explanations for every routed lead."""
    return [lead_explanation(lead) for lead in leads]
