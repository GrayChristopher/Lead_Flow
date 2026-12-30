"""End-to-end scoring, matching, routing, and summary reporting."""

from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from lead_engine.backtest import evaluate_backtest, render_backtest_text, write_backtest_outputs
from lead_engine.crm_sync import build_mock_payloads
from lead_engine.explain import build_explanations
from lead_engine.io_utils import load_csv, load_yaml, parse_datetime, write_csv
from lead_engine.matching import match_lead_to_account
from lead_engine.quality import detect_duplicates, lead_quality_report
from lead_engine.report import render_html_report, write_html_report
from lead_engine.routing import route_leads
from lead_engine.schema import validate_routing_config, validate_scoring_config
from lead_engine.scoring import (
    assign_lead_stage,
    person_total,
    score_account,
    score_engagement,
    score_fit,
    score_negative,
)
from lead_engine.simulate import render_simulation_text, simulate_inbound_day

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
    "fit_breakdown",
    "score_explanation",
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
    """Run scoring, matching, routing, backtest, simulation, and reporting."""
    scoring_config = validate_scoring_config(load_yaml(scoring_path))
    routing_config = validate_routing_config(load_yaml(routing_path))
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
    explanations = build_explanations(routed)

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    lead_rows = []
    explanation_by_id = {item["lead_id"]: item for item in explanations}
    for row in routed:
        explanation = explanation_by_id.get(row.get("lead_id", ""), {})
        lead_rows.append(
            {
                **row,
                "dq_issues": "; ".join(row.get("dq_issues") or []),
                "unknown_fields": "; ".join(dict.fromkeys(row.get("unknown_fields") or [])),
                "fit_breakdown": json.dumps(row.get("fit_breakdown") or []),
                "score_explanation": json.dumps(explanation),
            }
        )
    write_csv(output_dir / "scored_routed_leads.csv", lead_rows, LEAD_OUTPUT_FIELDS)
    write_csv(output_dir / "scored_accounts.csv", scored_accounts, ACCOUNT_OUTPUT_FIELDS)
    (output_dir / "summary_report.txt").write_text(summary, encoding="utf-8")
    (output_dir / "lead_explanations.json").write_text(
        json.dumps(explanations, indent=2), encoding="utf-8"
    )

    data_dir = Path(leads_path).resolve().parent
    backtest = None
    outcomes_path = data_dir / "historical_outcomes.csv"
    historical_leads_path = data_dir / "historical_leads.csv"
    historical_activities_path = data_dir / "historical_activities.csv"
    if outcomes_path.exists() and historical_leads_path.exists() and historical_activities_path.exists():
        historical_scored = score_lead_file(
            historical_leads_path,
            historical_activities_path,
            scoring_config,
        )
        backtest = evaluate_backtest(
            historical_scored,
            load_csv(outcomes_path),
            float(scoring_config.get("thresholds", {}).get("mql", 55)),
        )
        write_backtest_outputs(backtest, output_dir)
        (output_dir / "backtest.json").write_text(json.dumps(backtest, indent=2), encoding="utf-8")
        summary = summary + "\n" + render_backtest_text(backtest)

    inbound_path = data_dir / "inbound_day.csv"
    if inbound_path.exists():
        inbound_rows = load_csv(inbound_path)
        inbound_by_id = {row.get("lead_id", ""): row for row in inbound_rows}
        inbound_leads = []
        for lead in routed:
            stamped = dict(lead)
            inbound = inbound_by_id.get(lead.get("lead_id", ""))
            if inbound and inbound.get("created_at"):
                stamped["created_at"] = inbound["created_at"]
            inbound_leads.append(stamped)
        simulation = simulate_inbound_day(inbound_leads, accounts_by_id, routing_config)
    else:
        simulation = simulate_inbound_day(routed, accounts_by_id, routing_config)
    (output_dir / "simulation_report.txt").write_text(
        render_simulation_text(simulation), encoding="utf-8"
    )
    (output_dir / "simulation.json").write_text(json.dumps(simulation, indent=2), encoding="utf-8")
    summary = summary + "\n" + render_simulation_text(simulation)

    mapping_path = Path(scoring_path).resolve().parent / "field_mapping.yaml"
    if mapping_path.exists():
        payloads = build_mock_payloads(routed, scored_accounts, str(mapping_path))
        (output_dir / "mock_crm_payloads.json").write_text(
            json.dumps(payloads, indent=2), encoding="utf-8"
        )

    html = render_html_report(routed, scored_accounts, explanations, backtest, simulation, summary)
    write_html_report(output_dir / "report.html", html)
    (output_dir / "summary_report.txt").write_text(summary, encoding="utf-8")
    return {
        "leads": routed,
        "accounts": scored_accounts,
        "explanations": explanations,
        "backtest": backtest,
        "simulation": simulation,
        "summary": summary,
        "output_dir": str(output_dir),
    }


def score_lead_file(
    leads_path: str | Path,
    activities_path: str | Path,
    scoring_config: dict,
) -> list[dict]:
    """Score a lead file without routing."""
    leads = load_csv(leads_path)
    activities = load_csv(activities_path)
    as_of = _as_of(scoring_config)
    activities_by_lead: dict[str, list[dict]] = {}
    for activity in activities:
        activities_by_lead.setdefault(activity.get("lead_id", ""), []).append(activity)
    scored = []
    for lead in leads:
        fit = score_fit(lead, scoring_config.get("fit", {}))
        engagement = score_engagement(
            activities_by_lead.get(lead.get("lead_id", ""), []),
            scoring_config.get("engagement", {}),
            as_of,
        )
        negative = score_negative(lead, scoring_config.get("negative", {}))
        total = person_total(fit["fit_score"], engagement["engagement_score"], negative["negative_score"])
        scored.append({**lead, **fit, **engagement, **negative, "person_score": total})
    return scored


def build_summary(leads: list[dict], accounts: list[dict], as_of: datetime) -> str:
    """Build the plain-text pipeline summary."""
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
    lines += ["", "Snapshot SLA (hours open at as_of)"]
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
