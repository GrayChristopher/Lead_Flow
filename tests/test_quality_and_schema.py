from pathlib import Path

import pytest

from lead_engine.io_utils import is_unknown, load_yaml, parse_bool, parse_datetime
from lead_engine.quality import detect_duplicates, lead_quality_report, required_field_issues
from lead_engine.schema import ConfigError, validate_routing_config, validate_scoring_config

ROOT = Path(__file__).resolve().parent.parent


def test_unknown_tokens_do_not_treat_region_na_as_missing():
    assert is_unknown("")
    assert is_unknown("unknown")
    assert not is_unknown("NA")


def test_parse_bool_and_datetime_unknowns():
    assert parse_bool("") is None
    assert parse_bool("yes") is True
    assert parse_datetime("") is None
    assert parse_datetime("2026-12-15T18:00:00Z") is not None


def test_required_fields_and_invalid_email():
    issues = required_field_issues({"lead_id": "L-1", "email": "", "created_at": ""}, ["email", "created_at"])
    assert "missing required field: email" in issues
    report = lead_quality_report({"lead_id": "L-1", "email": "not-an-email", "created_at": "2026-12-15"}, ["email"])
    assert report["dq_status"] == "review"


def test_duplicate_name_company_when_email_missing():
    leads = [
        {"lead_id": "L-1", "email": "", "first_name": "Ada", "last_name": "West", "company_name": "Cobalt Ledger"},
        {"lead_id": "L-2", "email": "", "first_name": "Ada", "last_name": "West", "company_name": "Cobalt Ledger Inc"},
    ]
    dups = detect_duplicates(leads)
    assert dups["L-2"] == "L-1"


def test_records_without_identity_are_not_forced_into_duplicates():
    leads = [
        {"lead_id": "L-1", "email": "", "first_name": "", "company_name": ""},
        {"lead_id": "L-2", "email": "", "first_name": "", "company_name": ""},
    ]
    assert detect_duplicates(leads) == {}


def test_valid_configs_load():
    validate_scoring_config(load_yaml(ROOT / "config" / "scoring.yaml"))
    validate_routing_config(load_yaml(ROOT / "config" / "routing.yaml"))


def test_scoring_schema_rejects_inverted_thresholds():
    config = load_yaml(ROOT / "config" / "scoring.yaml")
    config["thresholds"]["sal"] = 10
    with pytest.raises(ConfigError, match="sal must be greater"):
        validate_scoring_config(config)


def test_routing_schema_rejects_unknown_pod():
    config = load_yaml(ROOT / "config" / "routing.yaml")
    config["territories"][0]["pod"] = "missing_pod"
    with pytest.raises(ConfigError, match="unknown pod"):
        validate_routing_config(config)


def test_scoring_schema_rejects_missing_fit_table():
    config = load_yaml(ROOT / "config" / "scoring.yaml")
    del config["fit"]["industry"]
    with pytest.raises(ConfigError, match="fit.industry"):
        validate_scoring_config(config)
