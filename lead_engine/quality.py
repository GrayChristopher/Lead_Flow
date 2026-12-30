"""Data quality guardrails.

Required fields are checked, duplicates are flagged, and unknown values stay
unknown. Missing firmographics are not filled from the matched account.
"""

from __future__ import annotations

from lead_engine.io_utils import is_unknown, known
from lead_engine.matching import email_domain, normalize_company_name

FIT_FIELDS = (
    "industry",
    "employee_band",
    "revenue_band",
    "region",
    "seniority",
    "persona",
    "title",
)


def required_field_issues(lead: dict, required_fields: list[str]) -> list[str]:
    """Return missing required-field issues for a lead."""
    issues = []
    for field in required_fields:
        if is_unknown(lead.get(field, "")):
            issues.append(f"missing required field: {field}")
    return issues


def unknown_fit_fields(lead: dict) -> list[str]:
    """Return fit fields that are unknown on the lead."""
    return [field for field in FIT_FIELDS if is_unknown(lead.get(field, ""))]


def duplicate_key(lead: dict) -> str:
    """Build the duplicate-detection key for a lead."""
    email = known(lead.get("email", "")).lower()
    if email:
        return f"email:{email}"
    name = " ".join(
        part for part in (known(lead.get("first_name", "")), known(lead.get("last_name", ""))) if part
    ).lower()
    company = normalize_company_name(lead.get("company_name", ""))
    if name and company:
        return f"name_company:{name}|{company}"
    return ""


def detect_duplicates(leads: list[dict]) -> dict[str, str]:
    """Map duplicate lead_id to the primary lead_id.

    The first record in file order is treated as the primary. Later records
    with the same key are duplicates. Records with no usable key are not
    guessed into a duplicate group.
    """
    seen: dict[str, str] = {}
    duplicates: dict[str, str] = {}
    for lead in leads:
        lead_id = known(lead.get("lead_id", ""))
        key = duplicate_key(lead)
        if not lead_id or not key:
            continue
        if key in seen:
            duplicates[lead_id] = seen[key]
        else:
            seen[key] = lead_id
    return duplicates


def lead_quality_report(
    lead: dict,
    required_fields: list[str],
    duplicate_of: str | None = None,
) -> dict:
    """Build the data-quality report for one lead."""
    issues = required_field_issues(lead, required_fields)
    unknowns = unknown_fit_fields(lead)
    if is_unknown(lead.get("email", "")):
        unknowns.append("email")
    if is_unknown(lead.get("company_name", "")) and is_unknown(lead.get("website", "")):
        unknowns.append("company_identity")
    if duplicate_of:
        issues.append(f"duplicate of {duplicate_of}")

    email = known(lead.get("email", ""))
    if email and "@" not in email:
        issues.append("email is present but not a valid address")
    if email and not email_domain(email):
        issues.append("email domain could not be parsed")

    status = "ok"
    if issues:
        status = "review"
    elif unknowns:
        status = "incomplete"

    return {
        "dq_status": status,
        "dq_issues": issues,
        "unknown_fields": unknowns,
        "duplicate_of": duplicate_of or "",
    }
