"""Compare a candidate config against the current config before deploying it."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from lead_engine.pipeline import run_pipeline


def _counts(result: dict) -> dict:
    stages = Counter(lead.get("lifecycle_stage", "Raw") for lead in result["leads"])
    routes = Counter(lead.get("routing_rule", "") for lead in result["leads"])
    owners = Counter(
        lead.get("assigned_owner") or lead.get("assigned_queue") or "unassigned"
        for lead in result["leads"]
    )
    return {"stages": dict(stages), "routes": dict(routes), "owners": dict(owners)}


def _delta(before: dict, after: dict) -> dict:
    keys = set(before) | set(after)
    return {key: after.get(key, 0) - before.get(key, 0) for key in sorted(keys)}


def run_whatif(
    leads_path: str | Path,
    accounts_path: str | Path,
    activities_path: str | Path,
    scoring_path: str | Path,
    routing_path: str | Path,
    candidate_scoring: str | Path | None,
    candidate_routing: str | Path | None,
    output_dir: str | Path,
) -> dict:
    """Compare a candidate config against the current config."""
    baseline = run_pipeline(
        leads_path, accounts_path, activities_path, scoring_path, routing_path, Path(output_dir) / "baseline"
    )
    candidate = run_pipeline(
        leads_path,
        accounts_path,
        activities_path,
        candidate_scoring or scoring_path,
        candidate_routing or routing_path,
        Path(output_dir) / "candidate",
    )
    before = _counts(baseline)
    after = _counts(candidate)
    report = {
        "synthetic": True,
        "disclaimer": "What-if comparison on synthetic sample data. Not a production forecast.",
        "baseline": before,
        "candidate": after,
        "stage_delta": _delta(before["stages"], after["stages"]),
        "routing_delta": _delta(before["routes"], after["routes"]),
        "owner_delta": _delta(before["owners"], after["owners"]),
    }
    lines = [
        "WHAT-IF CONFIG COMPARISON",
        report["disclaimer"],
        "",
        "Stage delta (candidate - baseline)",
    ]
    for key, value in report["stage_delta"].items():
        lines.append(f"  {key}: {value:+d}")
    lines += ["", "Routing rule delta"]
    for key, value in report["routing_delta"].items():
        lines.append(f"  {key}: {value:+d}")
    lines += ["", "Owner / queue delta"]
    for key, value in report["owner_delta"].items():
        lines.append(f"  {key}: {value:+d}")
    lines.append("")
    text = "\n".join(lines)
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    (Path(output_dir) / "whatif_report.txt").write_text(text, encoding="utf-8")
    report["text"] = text
    return report
