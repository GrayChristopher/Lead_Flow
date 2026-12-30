from datetime import datetime, timezone

from lead_engine.routing import (
    Rep,
    find_territory,
    is_within_working_hours,
    load_reps,
    next_working_moment,
    route_leads,
)

AS_OF = datetime(2026, 12, 15, 18, 0, tzinfo=timezone.utc)


def _base_routing(**overrides):
    config = {
        "sla_hours": {"MQL": 24, "Raw": None, "SAL": 4, "MQA": 8},
        "reroute_on_sla_breach": False,
        "named_accounts": [{"account_id": "ACC-001", "owner": "Morgan Ellis", "reason": "named"}],
        "reps": {
            "Morgan Ellis": {"timezone": "America/New_York", "capacity": 5, "available": True, "ooo": False},
            "Sam Ortiz": {"timezone": "America/Chicago", "capacity": 1, "available": True, "ooo": False},
            "Casey Nguyen": {"timezone": "America/New_York", "capacity": 1, "available": True, "ooo": False},
            "Jordan Hale": {"timezone": "America/New_York", "capacity": 2, "available": False, "ooo": True},
        },
        "territories": [
            {"name": "NA Mid-Market", "regions": ["NA"], "segments": ["Mid-Market"], "pod": "mm"},
            {"name": "NA Region", "regions": ["NA"], "segments": [], "pod": "mm"},
        ],
        "pods": {
            "mm": {
                "owners": [
                    {"name": "Sam Ortiz", "capacity": 1},
                    {"name": "Casey Nguyen", "capacity": 1},
                ]
            }
        },
        "fallback_queue": "Fallback",
        "review_queue": "Review",
        "nurture_queue": "Nurture",
    }
    config.update(overrides)
    return config


def test_account_owner_routing_when_account_exists():
    leads = [
        {
            "lead_id": "L-1",
            "account_id": "ACC-004",
            "lifecycle_stage": "MQL",
            "person_score": 60,
            "dq_status": "ok",
            "dq_issues": [],
            "region": "NA",
            "segment": "Mid-Market",
            "created_at": "2026-12-15T16:00:00Z",
        }
    ]
    accounts = {"ACC-004": {"account_id": "ACC-004", "owner": "Sam Ortiz", "region": "NA", "segment": "Mid-Market"}}
    routed = route_leads(leads, accounts, _base_routing(), AS_OF)[0]
    assert routed["assigned_owner"] == "Sam Ortiz"
    assert routed["routing_rule"] == "account_owner"


def test_capacity_exhaustion_goes_to_fallback():
    leads = []
    for index in range(3):
        leads.append(
            {
                "lead_id": f"L-{index}",
                "account_id": "",
                "lifecycle_stage": "MQL",
                "person_score": 60 - index,
                "dq_status": "ok",
                "dq_issues": [],
                "region": "NA",
                "segment": "Mid-Market",
                "created_at": "2026-12-15T16:00:00Z",
            }
        )
    routed = route_leads(leads, {}, _base_routing(), AS_OF)
    queues = [row["assigned_queue"] for row in routed]
    owners = [row["assigned_owner"] for row in routed if row["assigned_owner"]]
    assert len(owners) == 2
    assert "Fallback" in queues


def test_unavailable_owner_is_skipped():
    routing = _base_routing()
    routing["pods"]["mm"]["owners"] = [
        {"name": "Jordan Hale", "capacity": 2},
        {"name": "Casey Nguyen", "capacity": 1},
    ]
    lead = {
        "lead_id": "L-9",
        "account_id": "",
        "lifecycle_stage": "MQL",
        "person_score": 60,
        "dq_status": "ok",
        "dq_issues": [],
        "region": "NA",
        "segment": "Mid-Market",
        "created_at": "2026-12-15T16:00:00Z",
    }
    routed = route_leads([lead], {}, routing, AS_OF)[0]
    assert routed["assigned_owner"] == "Casey Nguyen"


def test_region_only_territory_fallback():
    territory, level = find_territory(
        {"region": "NA", "segment": ""},
        None,
        _base_routing()["territories"],
    )
    assert territory["name"] == "NA Region"
    assert level == "region_only"


def test_working_hours_and_next_open_window():
    rep = Rep(name="Kenji", timezone="Asia/Tokyo", work_start="09:00", work_end="18:00")
    # 18:00 UTC is 03:00 next day in Tokyo, outside hours.
    assert not is_within_working_hours(rep, AS_OF)
    nxt = next_working_moment(rep, AS_OF)
    assert is_within_working_hours(rep, nxt)


def test_sla_reroute_moves_breached_round_robin_lead():
    routing = _base_routing()
    routing["reroute_on_sla_breach"] = True
    routing["reps"]["Sam Ortiz"]["capacity"] = 2
    routing["reps"]["Casey Nguyen"]["capacity"] = 2
    routing["pods"]["mm"]["owners"] = [
        {"name": "Sam Ortiz", "capacity": 2},
        {"name": "Casey Nguyen", "capacity": 2},
    ]
    lead = {
        "lead_id": "L-SLA",
        "account_id": "",
        "lifecycle_stage": "SAL",
        "person_score": 80,
        "dq_status": "ok",
        "dq_issues": [],
        "region": "NA",
        "segment": "Mid-Market",
        "created_at": "2026-12-14T10:00:00Z",
    }
    routed = route_leads([lead], {}, routing, AS_OF)[0]
    assert routed["sla_status"] == "breached"
    assert routed["routing_rule"] == "sla_reroute"
    assert routed["assigned_owner"] != routed["original_owner"]


def test_load_reps_reads_capacity_from_pods():
    reps = load_reps(_base_routing())
    assert reps["Sam Ortiz"].capacity == 1
