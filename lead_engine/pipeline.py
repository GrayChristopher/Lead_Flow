"""End-to-end scoring, matching, routing, and summary reporting."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from lead_engine.io_utils import load_csv, load_yaml, parse_datetime, write_csv
from lead_engine.matching import match_lead_to_account
from lead_engine.quality import detect_duplicates, lead_quality_report
from lead_engine.routing import route_leads
from lead_engine.scoring import (
    assign_lead_stage,
    person_total,
    score_account,
    score_engagement,
    score_fit,
    score_negative,
)


LEAD_OUTPUT_FIELDS = [
    "lead_id",
    "email",
    "company_name",
    "account_id",
    "match_method",
    "match_confidence",
    "fit_score",
    "engagement_score",
    "negative_score",
    "person_score",
    "lifecycle_stage",
    "stage_reason",
    "assigned_owner",
    "assigned_queue",
    "routing_rule",
    "routing_audit",
    "sla_status",
    "hours_open",
    "dq_status",
    "dq_issues",
    "unknown_fields",
    "duplicate_of",
    "region",
    "segment",
    "created_at",
]

ACCOUNT_OUTPUT_FIELDS = [
    "account_id",
    "account_name",
    "domain",
    "account_fit_score",
    "account_engagement_score",
    "account_intent_score",
    "account_committee_bonus",
    "account_score",
    "account_stage",
    "account_stage_reason",
    "matched_lead_count",
    "engaged_contact_count",
    "named_owner",
    "intent_surge",
]


def _as_of(scoring_config: dict) -> datetime:
    parsed = parse_datetime(str(scoring_config.get("as_of", "")))
    return parsed or datetime.now(timezone.utc)


def run_pipeline(
    leads_path: str | Path,
    accounts_path: str | Path,
    activities_path: str | Path,
    scoring_path: str | Path,
    routing_path: str | Path,
    output_dir: str | Path,
) -> dict:
    scoring_config = load_yaml(scoring_path)
    routing_config = load_yaml(routing_path)
    leads = load_csv(leads_path)
    accounts = load_csv(accounts_path)
    activities = load_csv(activities_path)
    as_of = _as_of(scoring_config)

    activities_by_lead: dict[str, list[dict]] = {}
    for activity in activities:
        activities_by_lead.setdefault(activity.get("lead_id", ""), []).append(activity)

    required = scoring_config.get("quality", {}).get("required_fields", [])
    fuzzy = float(scoring_config.get("matching", {}).get("fuzzy_threshold", 0.88))
    duplicates = detect_duplicates(leads)
    accounts_by_id = {account["account_id"]: account for account in accounts if account.get("account_id")}

    scored_leads = []
    for lead in leads:
        quality = lead_quality_report(lead, required, duplicates.get(lead.get("lead_id", "")))
        match = match_lead_to_account(lead, accounts, fuzzy_threshold=fuzzy)
        fit = score_fit(lead, scoring_config.get("fit", {}))
        engagement = score_engagement(
            activities_by_lead.get(lead.get("lead_id", ""), []),
            scoring_config.get("engagement", {}),
            as_of,
        )
        negative = score_negative(lead, scoring_config.get("negative", {}))
        total = person_total(fit["fit_score"], engagement["engagement_score"], negative["negative_score"])
        scored_leads.append(
            {
                **lead,
                **match,
                **fit,
                **engagement,
                **negative,
                **quality,
                "person_score": total,
                "dq_issues": quality["dq_issues"],
                "unknown_fields": list(
                    dict.fromkeys(quality["unknown_fields"] + fit["fit_unknown_fields"])
                ),
            }
        )

    leads_by_account: dict[str, list[dict]] = {}
    for lead in scored_leads:
        if lead.get("account_id"):
            leads_by_account.setdefault(lead["account_id"], []).append(lead)

    scored_accounts = []
    for account in accounts:
        matched = leads_by_account.get(account.get("account_id", ""), [])
        rollup = score_account(account, matched, scoring_config, as_of)
        named_owner = ""
        for item in routing_config.get("named_accounts", []):
            if item.get("account_id") == account.get("account_id"):
                named_owner = item.get("owner", "")
        scored_accounts.append({**account, **rollup, "named_owner": named_owner})

    account_stage = {row["account_id"]: row["account_stage"] for row in scored_accounts}
    thresholds = scoring_config.get("thresholds", {})
    staged = []
    for lead in scored_leads:
        is_mqa = account_stage.get(lead.get("account_id", "")) == "MQA"
        stage, reason = assign_lead_stage(
            lead["person_score"],
            lead["fit_score"],
            is_mqa,
            thresholds,
            lead["dq_status"],
        )
        staged.append({**lead, "lifecycle_stage": stage, "stage_reason": reason})

    routed = route_leads(staged, accounts_by_id, routing_config, as_of)
    summary = build_summary(routed, scored_accounts, as_of)

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    lead_rows = []
    for row in routed:
        lead_rows.append(
            {
                **row,
                "dq_issues": "; ".join(row.get("dq_issues") or []),
                "unknown_fields": "; ".join(dict.fromkeys(row.get("unknown_fields") or [])),
            }
        )
    write_csv(output_dir / "scored_routed_leads.csv", lead_rows, LEAD_OUTPUT_FIELDS)
    write_csv(output_dir / "scored_accounts.csv", scored_accounts, ACCOUNT_OUTPUT_FIELDS)
    (output_dir / "summary_report.txt").write_text(summary, encoding="utf-8")
    return {
        "leads": routed,
        "accounts": scored_accounts,
        "summary": summary,
        "output_dir": str(output_dir),
    }


def build_summary(leads: list[dict], accounts: list[dict], as_of: datetime) -> str:
    stages = Counter(lead.get("lifecycle_stage", "Raw") for lead in leads)
    owners = Counter(
        lead.get("assigned_owner") or lead.get("assigned_queue") or "unassigned" for lead in leads
    )
    sla = Counter(lead.get("sla_status", "n/a") for lead in leads)
    dq = Counter(lead.get("dq_status", "ok") for lead in leads)
    rules = Counter(lead.get("routing_rule", "") for lead in leads)
    mqa_accounts = [account for account in accounts if account.get("account_stage") == "MQA"]
    dq_issues = [lead for lead in leads if lead.get("dq_status") != "ok"]

    lines = [
        "LEAD SCORING AND ROUTING SUMMARY",
        "Synthetic sample run. Figures are not real business results.",
        f"As of: {as_of.isoformat()}",
        f"Leads processed: {len(leads)}",
        f"Accounts processed: {len(accounts)}",
        f"MQA accounts: {len(mqa_accounts)}",
        "",
        "Stage distribution",
    ]
    for stage in ("SAL", "MQA", "MQL", "Raw"):
        lines.append(f"  {stage}: {stages.get(stage, 0)}")
    lines += ["", "Routing distribution"]
    for name, count in owners.most_common():
        lines.append(f"  {name}: {count}")
    lines += ["", "Routing rules"]
    for name, count in rules.most_common():
        lines.append(f"  {name}: {count}")
    lines += ["", "SLA status"]
    for name, count in sla.most_common():
        lines.append(f"  {name}: {count}")
    lines += ["", "Data quality"]
    for name, count in dq.most_common():
        lines.append(f"  {name}: {count}")
    lines.append(f"  records with issues or unknown fields: {len(dq_issues)}")
    if dq_issues:
        lines.append("  examples:")
        for lead in dq_issues[:8]:
            issues = lead.get("dq_issues") or []
            unknowns = list(dict.fromkeys(lead.get("unknown_fields") or []))
            detail = "; ".join(issues) if issues else "unknown: " + ", ".join(unknowns)
            lines.append(f"    {lead.get('lead_id')}: {detail}")
    lines += [
        "",
        "MQA accounts",
    ]
    if mqa_accounts:
        for account in mqa_accounts:
            lines.append(
                f"  {account.get('account_id')} {account.get('account_name')}: "
                f"score {account.get('account_score')} "
                f"({account.get('engaged_contact_count')} engaged contacts)"
            )
    else:
        lines.append("  none")
    lines.append("")
    return "\n".join(lines)
