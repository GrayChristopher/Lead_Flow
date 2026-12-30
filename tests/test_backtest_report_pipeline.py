from pathlib import Path

from lead_engine.backtest import evaluate_backtest
from lead_engine.cli import main
from lead_engine.decay import decay_points
from lead_engine.explain import lead_explanation
from lead_engine.io_utils import load_yaml
from lead_engine.pipeline import run_pipeline
from lead_engine.report import render_html_report
from lead_engine.scoring import score_account, score_engagement, score_fit
from lead_engine.simulate import simulate_inbound_day
from lead_engine.whatif import run_whatif

ROOT = Path(__file__).resolve().parent.parent


def test_decay_zero_half_life_returns_original_points():
    assert decay_points(8, 10, 0) == 8


def test_unmapped_activity_is_ignored():
    result = score_engagement(
        [{"activity_id": "A1", "activity_type": "mystery", "activity_at": "2026-12-15T10:00:00Z"}],
        {"max_points": 50, "activities": {"web_visit": {"points": 2, "half_life_days": 14, "cap": 10}}},
        __import__("datetime").datetime(2026, 12, 15, 18, 0, tzinfo=__import__("datetime").timezone.utc),
    )
    assert result["engagement_score"] == 0


def test_fit_breakdown_records_unknown_fields():
    result = score_fit(
        {"industry": "", "employee_band": "201-1000", "revenue_band": "", "region": "NA", "seniority": "VP", "persona": ""},
        {
            "max_points": 50,
            "industry": {"Software": 12},
            "employee_band": {"201-1000": 10},
            "revenue_band": {"50-250M": 8},
            "region": {"NA": 6},
            "seniority": {"VP": 8},
            "persona": {"Champion": 6},
        },
    )
    unknown_rules = [item for item in result["fit_breakdown"] if item["value"] == "unknown"]
    assert len(unknown_rules) >= 3


def test_account_intent_unknown_is_not_treated_as_no_intent():
    as_of = __import__("datetime").datetime(2026, 12, 15, 18, 0, tzinfo=__import__("datetime").timezone.utc)
    result = score_account(
        {"industry": "Software", "employee_band": "201-1000", "revenue_band": "50-250M", "region": "NA", "seniority": "", "persona": "", "intent_surge": ""},
        [],
        {
            "fit": {
                "max_points": 50,
                "industry": {"Software": 12},
                "employee_band": {"201-1000": 10},
                "revenue_band": {"50-250M": 8},
                "region": {"NA": 6},
                "seniority": {},
                "persona": {},
            },
            "engagement": {"activities": {"intent_surge": {"points": 12, "half_life_days": 14}}},
            "account_rollup": {},
            "thresholds": {"mqa_account": 90},
        },
        as_of,
    )
    assert "unknown" in result["intent_reason"]


def test_backtest_precision_recall_and_lift():
    leads = [{"lead_id": f"H-{i}", "person_score": score} for i, score in enumerate([10, 20, 50, 60, 80, 90], 1)]
    outcomes = [
        {"lead_id": "H-1", "opportunity_created": "false", "closed_won": "false"},
        {"lead_id": "H-2", "opportunity_created": "false", "closed_won": "false"},
        {"lead_id": "H-3", "opportunity_created": "true", "closed_won": "false"},
        {"lead_id": "H-4", "opportunity_created": "true", "closed_won": "true"},
        {"lead_id": "H-5", "opportunity_created": "true", "closed_won": "true"},
        {"lead_id": "H-6", "opportunity_created": "true", "closed_won": "false"},
    ]
    result = evaluate_backtest(leads, outcomes, 55)
    assert result["mql_metrics"]["precision"] == 1.0
    assert result["bands"][-1]["lift"] >= 1
    assert result["synthetic"] is True


def test_html_report_is_self_contained():
    html = render_html_report(
        [{"lifecycle_stage": "MQL", "person_score": 60, "assigned_owner": "Sam", "sla_status": "on_track"}],
        [{"account_stage": "MQA", "account_id": "ACC-1", "account_name": "Cobalt", "account_score": 90, "account_stage_reason": "ok"}],
        [{"lead_id": "L-1"}],
        {"bands": [{"band": "55-74", "lift": 1.5}], "gains": [{"depth_pct": 10, "gain_pct": 20}]},
        {
            "avg_speed_to_lead_minutes": 12,
            "median_speed_to_lead_minutes": 8,
            "sla_attainment_pct": 90.0,
            "sla_at_risk_pct": 6.0,
            "sla_breach_rate_pct": 4.0,
            "sla_rescued": 2,
            "clock_label": "Inbound-day speed-to-lead SLA",
            "load_imbalance": 1,
        },
        "summary",
    )
    assert "<svg" in html
    assert "Synthetic sample run" in html
    assert "Snapshot SLA" in html
    assert "Inbound-day" in html
    assert "http://" not in html
    assert "font-family: \"Segoe UI\"" in html


def test_lead_explanation_includes_routing_trace():
    explanation = lead_explanation(
        {
            "lead_id": "L-1",
            "fit_breakdown": [{"rule": "industry", "points": 12}],
            "engagement_details": [{"activity_type": "demo_request", "decayed_points": 18, "reason": "half-life"}],
            "routing_trace": ["named-account override"],
            "negative_reasons": ["personal email domain (-15)"],
        }
    )
    assert explanation["routing_trace"] == ["named-account override"]
    assert explanation["engagement_breakdown"][0]["points"] == 18


def test_pipeline_end_to_end(tmp_path):
    result = run_pipeline(
        ROOT / "data" / "sample_leads.csv",
        ROOT / "data" / "sample_accounts.csv",
        ROOT / "data" / "sample_activities.csv",
        ROOT / "config" / "scoring.yaml",
        ROOT / "config" / "routing.yaml",
        tmp_path,
    )
    assert (tmp_path / "report.html").exists()
    assert (tmp_path / "lead_explanations.json").exists()
    assert (tmp_path / "backtest_report.txt").exists()
    assert result["backtest"]["leads_evaluated"] == 240
    stages = {lead["lifecycle_stage"] for lead in result["leads"]}
    assert {"Raw", "MQL", "MQA", "SAL"} <= stages


def test_simulation_reports_speed_and_load():
    result = run_pipeline(
        ROOT / "data" / "sample_leads.csv",
        ROOT / "data" / "sample_accounts.csv",
        ROOT / "data" / "sample_activities.csv",
        ROOT / "config" / "scoring.yaml",
        ROOT / "config" / "routing.yaml",
        ROOT / "output" / "test_sim",
    )
    accounts = {account["account_id"]: account for account in result["accounts"]}
    routing = load_yaml(ROOT / "config" / "routing.yaml")
    sim = simulate_inbound_day(result["leads"], accounts, routing)
    assert sim["inbound_leads"] > 0
    assert "load_by_rep" in sim


def test_whatif_detects_stage_shift(tmp_path):
    report = run_whatif(
        ROOT / "data" / "sample_leads.csv",
        ROOT / "data" / "sample_accounts.csv",
        ROOT / "data" / "sample_activities.csv",
        ROOT / "config" / "scoring.yaml",
        ROOT / "config" / "routing.yaml",
        ROOT / "config" / "scoring_whatif.yaml",
        None,
        tmp_path,
    )
    assert "MQL" in report["stage_delta"] or "Raw" in report["stage_delta"]
    assert (tmp_path / "whatif_report.txt").exists()


def test_cli_generate_and_run(tmp_path, monkeypatch):
    main(["generate", "--out", str(tmp_path / "data")])
    assert (tmp_path / "data" / "historical_outcomes.csv").exists()
    main(
        [
            "run",
            "--leads",
            str(ROOT / "data" / "sample_leads.csv"),
            "--accounts",
            str(ROOT / "data" / "sample_accounts.csv"),
            "--activities",
            str(ROOT / "data" / "sample_activities.csv"),
            "--out",
            str(tmp_path / "out"),
        ]
    )
    assert (tmp_path / "out" / "report.html").exists()
