"""Fit, engagement, negative scoring, and lifecycle stage assignment.

Unknown firmographics contribute 0 points. They are not treated as a
negative fit signal and they are never inferred from another field.
"""

from __future__ import annotations

from datetime import datetime

from lead_engine.decay import decay_points
from lead_engine.io_utils import age_days, is_unknown, known, parse_bool, parse_datetime
from lead_engine.matching import email_domain, is_personal_email


def lookup_points(table: dict, value: str) -> tuple[float, bool]:
    """Return (points, is_unknown_value)."""
    if is_unknown(value):
        return 0.0, True
    if value in table:
        return float(table[value]), False
    lowered = {str(key).lower(): points for key, points in table.items()}
    if value.lower() in lowered:
        return float(lowered[value.lower()]), False
    return 0.0, False


def score_fit(lead: dict, fit_config: dict) -> dict:
    """Score firmographic and persona fit without inferring missing values."""
    dimensions = {}
    unknown_fields = []
    unmapped_fields = []
    breakdown = []
    total = 0.0
    for field in ("industry", "employee_band", "revenue_band", "region", "seniority", "persona"):
        table = fit_config.get(field, {})
        raw_value = lead.get(field, "")
        points, unknown = lookup_points(table, raw_value)
        dimensions[field] = points
        total += points
        if unknown:
            unknown_fields.append(field)
            breakdown.append(
                {
                    "rule": field,
                    "value": "unknown",
                    "points": 0.0,
                    "reason": "unknown value; 0 points, not inferred",
                }
            )
        elif known(raw_value) and points == 0 and known(raw_value).lower() not in {
            str(k).lower() for k in table
        }:
            unmapped_fields.append(field)
            breakdown.append(
                {
                    "rule": field,
                    "value": known(raw_value),
                    "points": 0.0,
                    "reason": "unmapped value; 0 points, not guessed",
                }
            )
        else:
            breakdown.append(
                {
                    "rule": field,
                    "value": known(raw_value),
                    "points": points,
                    "reason": f"{field} scored from config",
                }
            )
    max_points = float(fit_config.get("max_points", 50))
    uncapped = total
    total = min(total, max_points)
    if uncapped > max_points:
        breakdown.append(
            {
                "rule": "fit_cap",
                "value": str(max_points),
                "points": round(total - uncapped, 2),
                "reason": f"fit capped at {max_points}",
            }
        )
    return {
        "fit_score": round(total, 2),
        "fit_dimensions": dimensions,
        "fit_breakdown": breakdown,
        "fit_unknown_fields": unknown_fields,
        "fit_unmapped_fields": unmapped_fields,
    }


def score_engagement(
    activities: list[dict],
    engagement_config: dict,
    as_of: datetime,
) -> dict:
    """Score decayed engagement and withhold points for missing timestamps."""
    activity_cfg = engagement_config.get("activities", {})
    raw_by_type: dict[str, float] = {}
    details = []
    skipped_unknown_time = 0

    for activity in activities:
        activity_type = known(activity.get("activity_type", ""))
        spec = activity_cfg.get(activity_type)
        if not spec:
            details.append(
                {
                    "activity_id": activity.get("activity_id", ""),
                    "activity_type": activity_type or "unknown",
                    "points": 0.0,
                    "reason": "unmapped activity type; ignored rather than guessed",
                }
            )
            continue
        event_at = parse_datetime(activity.get("activity_at", ""))
        age = age_days(event_at, as_of)
        if age is None:
            skipped_unknown_time += 1
            details.append(
                {
                    "activity_id": activity.get("activity_id", ""),
                    "activity_type": activity_type,
                    "points": 0.0,
                    "reason": "activity timestamp unknown; points withheld",
                }
            )
            continue
        base = float(spec.get("points", 0))
        half_life = float(spec.get("half_life_days", 30))
        decayed = decay_points(base, age, half_life)
        raw_by_type[activity_type] = raw_by_type.get(activity_type, 0.0) + decayed
        details.append(
            {
                "activity_id": activity.get("activity_id", ""),
                "activity_type": activity_type,
                "age_days": round(age, 2),
                "base_points": base,
                "decayed_points": round(decayed, 2),
                "reason": f"half-life {half_life} days",
            }
        )

    capped_total = 0.0
    capped_by_type = {}
    for activity_type, spec in activity_cfg.items():
        raw = raw_by_type.get(activity_type, 0.0)
        cap = float(spec.get("cap", raw))
        capped = min(raw, cap)
        capped_by_type[activity_type] = round(capped, 2)
        capped_total += capped

    max_points = float(engagement_config.get("max_points", 50))
    capped_total = min(capped_total, max_points)
    return {
        "engagement_score": round(capped_total, 2),
        "engagement_by_type": capped_by_type,
        "engagement_details": details,
        "engagement_unknown_timestamps": skipped_unknown_time,
    }


def score_negative(lead: dict, negative_config: dict, personal_domains: set[str] | None = None) -> dict:
    """Apply negative scoring for competitor, personal, and invalid signals."""
    reasons = []
    total = 0.0
    competitor_domains = {d.lower() for d in negative_config.get("competitor_domains", [])}
    domain = email_domain(lead.get("email", "")) or ""
    website_domain = ""
    if known(lead.get("website", "")):
        from lead_engine.matching import normalize_domain

        website_domain = normalize_domain(lead.get("website", ""))

    if (domain and domain in competitor_domains) or (
        website_domain and website_domain in competitor_domains
    ):
        points = float(negative_config.get("competitor", 0))
        total += points
        reasons.append(f"competitor domain ({points})")

    if known(lead.get("email", "")) and is_personal_email(lead.get("email", ""), personal_domains):
        points = float(negative_config.get("personal_email", 0))
        total += points
        reasons.append(f"personal email domain ({points})")

    unsubscribed = parse_bool(lead.get("unsubscribed", ""))
    if unsubscribed is True:
        points = float(negative_config.get("unsubscribed", 0))
        total += points
        reasons.append(f"unsubscribed ({points})")

    email_status = known(lead.get("email_status", "")).lower()
    if email_status == "bounced":
        points = float(negative_config.get("bounced", 0))
        total += points
        reasons.append(f"bounced email ({points})")

    persona = known(lead.get("persona", "")).lower()
    title = known(lead.get("title", "")).lower()
    job_seeker_tokens = [t.lower() for t in negative_config.get("job_seeker_tokens", [])]
    if persona in {"job seeker", "student"} or any(token in title for token in job_seeker_tokens):
        points = float(negative_config.get("student_or_job_seeker", 0))
        total += points
        reasons.append(f"student or job seeker signal ({points})")

    return {
        "negative_score": round(total, 2),
        "negative_reasons": reasons,
    }


def person_total(fit_score: float, engagement_score: float, negative_score: float) -> float:
    """Combine fit, engagement, and negative scores."""
    return round(fit_score + engagement_score + negative_score, 2)


def assign_lead_stage(
    total_score: float,
    fit_score: float,
    account_is_mqa: bool,
    thresholds: dict,
    dq_status: str,
) -> tuple[str, str]:
    """Map score, fit, account MQA status, and data quality to a lifecycle stage."""
    if dq_status == "review":
        return "Raw", "held at Raw because data-quality review is required"

    sal = float(thresholds.get("sal", 75))
    mql = float(thresholds.get("mql", 55))
    min_fit = float(thresholds.get("min_fit_for_mql", 18))
    mqa_floor = float(thresholds.get("mqa_person_floor", 40))

    if total_score >= sal and fit_score >= min_fit:
        return "SAL", f"person score {total_score} >= SAL threshold {sal} and fit {fit_score} >= {min_fit}"
    if account_is_mqa and total_score >= mqa_floor:
        return "MQA", (
            f"account is marketing-qualified and person score {total_score} "
            f">= MQA person floor {mqa_floor}"
        )
    if total_score >= mql and fit_score >= min_fit:
        return "MQL", f"person score {total_score} >= MQL threshold {mql} and fit {fit_score} >= {min_fit}"
    if total_score >= mql and fit_score < min_fit:
        return "Raw", (
            f"person score {total_score} meets MQL points but fit {fit_score} "
            f"is below minimum fit {min_fit}"
        )
    return "Raw", f"person score {total_score} is below MQL threshold {mql}"


def score_account(
    account: dict,
    matched_leads: list[dict],
    scoring_config: dict,
    as_of: datetime,
) -> dict:
    """Roll matched-lead engagement up to an account score and MQA stage."""
    fit = score_fit(account, scoring_config.get("fit", {}))
    rollup = scoring_config.get("account_rollup", {})
    engagement_cap = float(rollup.get("engagement_cap", 50))
    committee_bonus = float(rollup.get("buying_committee_bonus", 5))
    committee_cap = float(rollup.get("buying_committee_cap", 15))
    engaged_floor = float(rollup.get("engaged_contact_floor", 8))

    engagement_sum = sum(float(lead.get("engagement_score", 0)) for lead in matched_leads)
    engagement = min(engagement_sum, engagement_cap)

    intent_points = 0.0
    intent_reason = "intent unknown or not in surge"
    intent_flag = known(account.get("intent_surge", "")).lower()
    if intent_flag == "yes":
        intent_cfg = scoring_config.get("engagement", {}).get("activities", {}).get("intent_surge", {})
        event_at = parse_datetime(account.get("intent_as_of", ""))
        age = age_days(event_at, as_of)
        if age is None:
            intent_reason = "intent surge flagged but timestamp unknown; points withheld"
        else:
            intent_points = decay_points(
                float(intent_cfg.get("points", 12)),
                age,
                float(intent_cfg.get("half_life_days", 14)),
            )
            intent_reason = f"account intent surge decayed to {intent_points:.2f}"
    elif is_unknown(account.get("intent_surge", "")):
        intent_reason = "intent surge unknown; treated as unknown, not as no intent"

    engaged_contacts = [
        lead for lead in matched_leads if float(lead.get("engagement_score", 0)) >= engaged_floor
    ]
    extra_contacts = max(len(engaged_contacts) - 1, 0)
    committee = min(extra_contacts * committee_bonus, committee_cap)

    total = round(fit["fit_score"] + engagement + intent_points + committee, 2)
    threshold = float(scoring_config.get("thresholds", {}).get("mqa_account", 60))
    min_contacts = int(rollup.get("min_engaged_contacts_for_mqa", 1))
    is_mqa = total >= threshold and len(engaged_contacts) >= min_contacts
    if is_mqa:
        reason = (
            f"account score {total} >= MQA threshold {threshold} with "
            f"{len(engaged_contacts)} engaged contact(s)"
        )
        stage = "MQA"
    else:
        reason = (
            f"account score {total} / engaged contacts {len(engaged_contacts)} "
            f"did not meet MQA threshold {threshold}"
        )
        stage = "Open"

    return {
        "account_fit_score": fit["fit_score"],
        "account_engagement_score": round(engagement, 2),
        "account_intent_score": round(intent_points, 2),
        "account_committee_bonus": round(committee, 2),
        "account_score": total,
        "account_stage": stage,
        "account_stage_reason": reason,
        "intent_reason": intent_reason,
        "matched_lead_count": len(matched_leads),
        "engaged_contact_count": len(engaged_contacts),
        "account_fit_unknown_fields": fit["fit_unknown_fields"],
    }
