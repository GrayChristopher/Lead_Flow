from datetime import datetime, timezone

from lead_engine.decay import decay_points
from lead_engine.matching import match_lead_to_account, normalize_company_name, normalize_domain
from lead_engine.quality import detect_duplicates, lead_quality_report
from lead_engine.routing import RoundRobin, route_leads, sla_status
from lead_engine.scoring import assign_lead_stage, score_engagement, score_fit, score_negative


AS_OF = datetime(2026, 12, 15, 18, 0, tzinfo=timezone.utc)

FIT = {
    "max_points": 50,
    "industry": {"Software": 12, "Retail": 6},
    "employee_band": {"201-1000": 10},
    "revenue_band": {"50-250M": 8},
    "region": {"NA": 6},
    "seniority": {"VP": 8, "Director": 7},
    "persona": {"Champion": 6, "End User": 2},
}

ENGAGEMENT = {
    "max_points": 50,
    "activities": {
        "web_visit": {"points": 2, "half_life_days": 14, "cap": 10},
        "demo_request": {"points": 20, "half_life_days": 21, "cap": 20},
        "content_download": {"points": 8, "half_life_days": 30, "cap": 16},
    },
}


def test_decay_halves_at_half_life():
    assert decay_points(20, 21, 21) == 10
    assert decay_points(20, 0, 21) == 20
    assert decay_points(20, None, 21) == 0


def test_unknown_fit_fields_score_zero_and_are_not_inferred():
    lead = {
        "industry": "",
        "employee_band": "unknown",
        "revenue_band": "50-250M",
        "region": "NA",
        "seniority": "VP",
        "persona": "Champion",
    }
    result = score_fit(lead, FIT)
    assert result["fit_dimensions"]["industry"] == 0
    assert result["fit_dimensions"]["employee_band"] == 0
    assert "industry" in result["fit_unknown_fields"]
    assert result["fit_score"] == 28


def test_engagement_decay_and_unknown_timestamp():
    activities = [
        {"activity_id": "A1", "activity_type": "demo_request", "activity_at": "2026-11-24T18:00:00Z"},
        {"activity_id": "A2", "activity_type": "web_visit", "activity_at": ""},
    ]
    result = score_engagement(activities, ENGAGEMENT, AS_OF)
    assert result["engagement_unknown_timestamps"] == 1
    assert 9.5 <= result["engagement_score"] <= 10.5


def test_negative_scoring_personal_and_competitor():
    personal = score_negative(
        {"email": "a@gmail.com", "persona": "End User", "title": "Analyst"},
        {"personal_email": -15, "competitor": -40, "competitor_domains": ["rivalstack.example"]},
    )
    competitor = score_negative(
        {"email": "a@rivalstack.example", "website": "https://rivalstack.example"},
        {"personal_email": -15, "competitor": -40, "competitor_domains": ["rivalstack.example"]},
    )
    assert personal["negative_score"] == -15
    assert competitor["negative_score"] == -40


def test_domain_normalization_and_match():
    assert normalize_domain("https://www.Cobalt-Ledger.example/path") == "cobalt-ledger.example"
    assert normalize_company_name("Cobalt Ledger, Inc.") == "cobalt ledger"
    accounts = [
        {"account_id": "ACC-004", "account_name": "Cobalt Ledger", "domain": "cobalt-ledger.example"}
    ]
    domain_match = match_lead_to_account(
        {"email": "pat@cobalt-ledger.example", "website": "", "company_name": "Other"},
        accounts,
    )
    fuzzy_match = match_lead_to_account(
        {"email": "pat@gmail.com", "website": "", "company_name": "Cobalt Ledger Inc"},
        accounts,
    )
    unmatched = match_lead_to_account(
        {"email": "pat@gmail.com", "website": "", "company_name": "Totally Different LLC"},
        accounts,
    )
    assert domain_match["match_method"] == "domain"
    assert fuzzy_match["match_method"] == "fuzzy_name"
    assert unmatched["account_id"] == ""


def test_duplicate_and_required_fields():
    leads = [
        {"lead_id": "L-001", "email": "a@example.com"},
        {"lead_id": "L-002", "email": "a@example.com"},
        {"lead_id": "L-003", "email": ""},
    ]
    dups = detect_duplicates(leads)
    assert dups["L-002"] == "L-001"
    report = lead_quality_report(leads[2], ["lead_id", "email", "created_at"])
    assert report["dq_status"] == "review"
    assert "missing required field: email" in report["dq_issues"]


def test_stage_thresholds():
    thresholds = {"sal": 75, "mql": 55, "min_fit_for_mql": 18, "mqa_person_floor": 38}
    assert assign_lead_stage(80, 30, False, thresholds, "ok")[0] == "SAL"
    assert assign_lead_stage(60, 25, False, thresholds, "ok")[0] == "MQL"
    assert assign_lead_stage(40, 20, True, thresholds, "ok")[0] == "MQA"
    assert assign_lead_stage(60, 10, False, thresholds, "ok")[0] == "Raw"
    assert assign_lead_stage(80, 30, False, thresholds, "review")[0] == "Raw"


def test_round_robin_capacity_and_named_override():
    picker = RoundRobin([{"name": "A", "capacity": 1}, {"name": "B", "capacity": 1}])
    assert picker.assign()[0] == "A"
    assert picker.assign()[0] == "B"
    assert picker.assign()[0] is None

    routing = {
        "sla_hours": {"MQL": 24, "Raw": None, "SAL": 4, "MQA": 8},
        "named_accounts": [{"account_id": "ACC-001", "owner": "Morgan Ellis", "reason": "named"}],
        "territories": [
            {"name": "NA Mid-Market", "regions": ["NA"], "segments": ["Mid-Market"], "pod": "mm"}
        ],
        "pods": {"mm": {"owners": [{"name": "Sam Ortiz", "capacity": 1}]}},
        "fallback_queue": "Fallback",
        "review_queue": "Review",
        "nurture_queue": "Nurture",
    }
    leads = [
        {
            "lead_id": "L-010",
            "account_id": "ACC-001",
            "lifecycle_stage": "MQL",
            "person_score": 60,
            "dq_status": "ok",
            "dq_issues": [],
            "region": "NA",
            "segment": "Enterprise",
            "created_at": "2026-12-15T16:00:00Z",
        },
        {
            "lead_id": "L-011",
            "account_id": "",
            "lifecycle_stage": "MQL",
            "person_score": 58,
            "dq_status": "ok",
            "dq_issues": [],
            "region": "NA",
            "segment": "Mid-Market",
            "created_at": "2026-12-14T18:00:00Z",
        },
        {
            "lead_id": "L-012",
            "account_id": "",
            "lifecycle_stage": "MQL",
            "person_score": 57,
            "dq_status": "ok",
            "dq_issues": [],
            "region": "NA",
            "segment": "Mid-Market",
            "created_at": "2026-12-10T18:00:00Z",
        },
        {
            "lead_id": "L-013",
            "account_id": "",
            "lifecycle_stage": "MQL",
            "person_score": 56,
            "dq_status": "review",
            "dq_issues": ["duplicate of L-011"],
            "region": "NA",
            "segment": "Mid-Market",
            "created_at": "2026-12-15T10:00:00Z",
        },
    ]
    routed = {row["lead_id"]: row for row in route_leads(leads, {}, routing, AS_OF)}
    assert routed["L-010"]["assigned_owner"] == "Morgan Ellis"
    assert routed["L-010"]["routing_rule"] == "named_account"
    assert routed["L-011"]["assigned_owner"] == "Sam Ortiz"
    assert routed["L-012"]["assigned_queue"] == "Fallback"
    assert routed["L-013"]["assigned_queue"] == "Review"
    assert "named-account override" in routed["L-010"]["routing_audit"]


def test_sla_breach_and_unknown_created_at():
    breached = sla_status("SAL", "2026-12-14T18:00:00Z", AS_OF, {"SAL": 4})
    unknown = sla_status("MQL", "", AS_OF, {"MQL": 24})
    raw = sla_status("Raw", "2026-12-15T10:00:00Z", AS_OF, {"Raw": None})
    assert breached["sla_status"] == "breached"
    assert unknown["sla_status"] == "unknown"
    assert raw["sla_status"] == "n/a"
