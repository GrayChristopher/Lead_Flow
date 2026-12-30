from datetime import datetime, timezone

from lead_engine.scoring import assign_lead_stage, score_engagement, score_negative

AS_OF = datetime(2026, 12, 15, 18, 0, tzinfo=timezone.utc)


def test_engagement_cap_limits_repeated_visits():
    activities = [
        {"activity_id": f"A{i}", "activity_type": "web_visit", "activity_at": "2026-12-15T12:00:00Z"}
        for i in range(20)
    ]
    result = score_engagement(
        activities,
        {"max_points": 50, "activities": {"web_visit": {"points": 2, "half_life_days": 14, "cap": 10}}},
        AS_OF,
    )
    assert result["engagement_score"] == 10


def test_negative_unsubscribe_and_bounce_stack():
    result = score_negative(
        {"email": "a@cobalt-ledger.example", "unsubscribed": "true", "email_status": "bounced", "persona": "Champion", "title": "VP"},
        {"unsubscribed": -50, "bounced": -25, "personal_email": -15, "competitor": -40, "competitor_domains": []},
    )
    assert result["negative_score"] == -75


def test_mql_requires_minimum_fit():
    stage, reason = assign_lead_stage(70, 10, False, {"mql": 55, "sal": 75, "min_fit_for_mql": 18, "mqa_person_floor": 40}, "ok")
    assert stage == "Raw"
    assert "minimum fit" in reason


def test_student_title_triggers_negative_score():
    result = score_negative(
        {"email": "a@school.example", "title": "Marketing Intern", "persona": "End User"},
        {"student_or_job_seeker": -30, "job_seeker_tokens": ["intern"], "competitor_domains": []},
    )
    assert result["negative_score"] == -30
