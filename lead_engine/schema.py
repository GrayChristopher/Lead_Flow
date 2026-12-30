"""YAML config validation with explicit error messages."""

from __future__ import annotations

from typing import Any


class ConfigError(ValueError):
    """Raised when a scoring or routing config is invalid."""


def _require_mapping(config: dict, key: str, path: str) -> dict:
    value = config.get(key)
    if not isinstance(value, dict):
        raise ConfigError(f"{path}.{key} must be a mapping")
    return value


def _require_number(value: Any, path: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError(f"{path} must be a number")
    return float(value)


def validate_scoring_config(config: dict) -> dict:
    """Validate scoring YAML and raise ConfigError with a clear message."""
    if not isinstance(config, dict):
        raise ConfigError("scoring config must be a mapping")
    fit = _require_mapping(config, "fit", "scoring")
    for field in ("industry", "employee_band", "revenue_band", "region", "seniority", "persona"):
        table = fit.get(field)
        if not isinstance(table, dict) or not table:
            raise ConfigError(f"scoring.fit.{field} must be a non-empty mapping of value to points")
        for label, points in table.items():
            _require_number(points, f"scoring.fit.{field}.{label}")
    engagement = _require_mapping(config, "engagement", "scoring")
    activities = engagement.get("activities")
    if not isinstance(activities, dict) or not activities:
        raise ConfigError("scoring.engagement.activities must be a non-empty mapping")
    for name, spec in activities.items():
        if not isinstance(spec, dict):
            raise ConfigError(f"scoring.engagement.activities.{name} must be a mapping")
        _require_number(spec.get("points"), f"scoring.engagement.activities.{name}.points")
        half_life = _require_number(
            spec.get("half_life_days"), f"scoring.engagement.activities.{name}.half_life_days"
        )
        if half_life <= 0:
            raise ConfigError(f"scoring.engagement.activities.{name}.half_life_days must be > 0")
    thresholds = _require_mapping(config, "thresholds", "scoring")
    for key in ("mql", "sal", "min_fit_for_mql", "mqa_account", "mqa_person_floor"):
        _require_number(thresholds.get(key), f"scoring.thresholds.{key}")
    if float(thresholds["sal"]) < float(thresholds["mql"]):
        raise ConfigError("scoring.thresholds.sal must be greater than or equal to mql")
    _require_mapping(config, "negative", "scoring")
    _require_mapping(config, "account_rollup", "scoring")
    quality = config.get("quality", {})
    if quality and not isinstance(quality.get("required_fields", []), list):
        raise ConfigError("scoring.quality.required_fields must be a list")
    return config


def validate_routing_config(config: dict) -> dict:
    """Validate routing YAML and raise ConfigError with a clear message."""
    if not isinstance(config, dict):
        raise ConfigError("routing config must be a mapping")
    sla = _require_mapping(config, "sla_hours", "routing")
    for stage, hours in sla.items():
        if hours is None:
            continue
        _require_number(hours, f"routing.sla_hours.{stage}")
    territories = config.get("territories")
    if not isinstance(territories, list) or not territories:
        raise ConfigError("routing.territories must be a non-empty list")
    pods = _require_mapping(config, "pods", "routing")
    for index, territory in enumerate(territories):
        if not isinstance(territory, dict):
            raise ConfigError(f"routing.territories[{index}] must be a mapping")
        if not territory.get("name"):
            raise ConfigError(f"routing.territories[{index}].name is required")
        pod = territory.get("pod")
        if pod not in pods:
            raise ConfigError(
                f"routing.territories[{index}] references unknown pod '{pod}'"
            )
    for pod_name, spec in pods.items():
        owners = spec.get("owners") if isinstance(spec, dict) else None
        if not isinstance(owners, list) or not owners:
            raise ConfigError(f"routing.pods.{pod_name}.owners must be a non-empty list")
        for owner in owners:
            if not owner.get("name"):
                raise ConfigError(f"routing.pods.{pod_name} has an owner with no name")
            if "capacity" in owner:
                capacity = _require_number(owner.get("capacity"), f"routing.pods.{pod_name}.capacity")
                if capacity < 0:
                    raise ConfigError(f"routing.pods.{pod_name} capacity must be >= 0")
    named = config.get("named_accounts", [])
    if named and not isinstance(named, list):
        raise ConfigError("routing.named_accounts must be a list")
    for item in named:
        if not item.get("account_id") or not item.get("owner"):
            raise ConfigError("each named account needs account_id and owner")
    reps = config.get("reps", {})
    if reps and not isinstance(reps, (dict, list)):
        raise ConfigError("routing.reps must be a mapping or list")
    return config
