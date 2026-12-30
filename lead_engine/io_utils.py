"""CSV and YAML helpers. Empty cells stay empty. Nothing is inferred."""

from __future__ import annotations

import csv
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

UNKNOWN_TOKENS = {"", "unknown", "n/a", "none", "null", "-"}


def clean(value: Any) -> str:
    """Normalize whitespace and convert missing values to empty strings."""
    if value is None:
        return ""
    return " ".join(str(value).strip().split())


def is_unknown(value: Any) -> bool:
    """Return True when a value is blank or an unknown token."""
    return clean(value).lower() in UNKNOWN_TOKENS


def known(value: Any) -> str:
    """Return a cleaned value, or empty string when unknown."""
    text = clean(value)
    return "" if is_unknown(text) else text


def load_yaml(path: str | Path) -> dict:
    """Load a YAML mapping from disk."""
    with open(path, encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Config {path} must be a mapping")
    return data


def load_csv(path: str | Path) -> list[dict[str, str]]:
    """Load a CSV file into a list of cleaned row dictionaries."""
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        rows = []
        for raw in reader:
            rows.append({key: clean(value) for key, value in raw.items() if key})
        return rows


def write_csv(path: str | Path, rows: list[dict], fieldnames: list[str]) -> None:
    """Write rows to CSV using the provided field order."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in fieldnames})


def parse_datetime(value: str) -> datetime | None:
    """Parse an ISO-like timestamp, or return None when unknown."""
    text = known(value)
    if not text:
        return None
    text = text.replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
            try:
                parsed = datetime.strptime(text, fmt)
                break
            except ValueError:
                parsed = None
        if parsed is None:
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def parse_bool(value: Any) -> bool | None:
    """Parse a boolean-like value, or return None when unknown."""
    text = clean(value).lower()
    if text in UNKNOWN_TOKENS:
        return None
    if text in {"1", "true", "yes", "y"}:
        return True
    if text in {"0", "false", "no", "n"}:
        return False
    return None


def age_days(event_at: datetime | None, as_of: datetime) -> float | None:
    """Return age in days, or None when the event time is unknown."""
    if event_at is None:
        return None
    delta = as_of - event_at
    return max(delta.total_seconds() / 86400.0, 0.0)
