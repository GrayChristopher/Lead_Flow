from pathlib import Path

import pytest

from lead_engine.cli import main
from lead_engine.decay import decay_points
from lead_engine.io_utils import load_yaml, parse_bool, parse_datetime
from lead_engine.schema import ConfigError, validate_routing_config, validate_scoring_config
from lead_engine.simulate import _median, _pct

ROOT = Path(__file__).resolve().parent.parent


def test_decay_zero_points_short_circuit():
    assert decay_points(0, 10, 14) == 0


def test_parse_datetime_alternate_formats_and_invalid():
    assert parse_datetime("2026-12-15 18:00:00") is not None
    assert parse_datetime("2026-12-15") is not None
    assert parse_datetime("not-a-date") is None


def test_parse_bool_false_and_unrecognized():
    assert parse_bool("no") is False
    assert parse_bool("maybe") is None


def test_load_yaml_rejects_non_mapping(tmp_path):
    path = tmp_path / "bad.yaml"
    path.write_text("- just a list\n", encoding="utf-8")
    with pytest.raises(ValueError, match="must be a mapping"):
        load_yaml(path)


def test_scoring_schema_rejects_bad_activity_and_half_life():
    config = load_yaml(ROOT / "config" / "scoring.yaml")
    config["engagement"]["activities"]["web_visit"] = "bad"
    with pytest.raises(ConfigError, match="must be a mapping"):
        validate_scoring_config(config)
    config = load_yaml(ROOT / "config" / "scoring.yaml")
    config["engagement"]["activities"]["web_visit"]["half_life_days"] = 0
    with pytest.raises(ConfigError, match="half_life_days must be > 0"):
        validate_scoring_config(config)


def test_routing_schema_rejects_empty_territories_and_bad_named_account():
    config = load_yaml(ROOT / "config" / "routing.yaml")
    config["territories"] = []
    with pytest.raises(ConfigError, match="non-empty list"):
        validate_routing_config(config)
    config = load_yaml(ROOT / "config" / "routing.yaml")
    config["named_accounts"] = [{"account_id": "ACC-001"}]
    with pytest.raises(ConfigError, match="account_id and owner"):
        validate_routing_config(config)


def test_median_and_percent_helpers():
    assert _median([]) == 0.0
    assert _median([5, 1, 9]) == 5
    assert _median([2, 4]) == 3
    assert _pct(1, 0) == 0.0
    assert _pct(1, 4) == 25.0


def test_cli_whatif(tmp_path):
    main(
        [
            "whatif",
            "--leads",
            str(ROOT / "data" / "sample_leads.csv"),
            "--accounts",
            str(ROOT / "data" / "sample_accounts.csv"),
            "--activities",
            str(ROOT / "data" / "sample_activities.csv"),
            "--out",
            str(tmp_path),
        ]
    )
    assert (tmp_path / "whatif_report.txt").exists()
