"""Backtest the scoring model against synthetic historical outcomes.

Scores are ranking scores, not calibrated probabilities. Conversion, lift,
precision, recall, and threshold recommendations are computed from the
synthetic outcome file and must not be read as real business results.
"""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from lead_engine.io_utils import parse_bool, write_csv

BANDS = (
    (0, 40, "0-39"),
    (40, 55, "40-54"),
    (55, 75, "55-74"),
    (75, 1000, "75+"),
)


def _band(score: float) -> str:
    for low, high, label in BANDS:
        if low <= score < high:
            return label
    return "75+"


def _truth(value: str) -> bool:
    parsed = parse_bool(value)
    return bool(parsed)


def evaluate_backtest(
    scored_leads: list[dict],
    outcomes: list[dict],
    mql_threshold: float,
) -> dict:
    """Evaluate scored leads against synthetic historical outcomes."""
    outcome_by_id = {row.get("lead_id", ""): row for row in outcomes}
    rows = []
    for lead in scored_leads:
        outcome = outcome_by_id.get(lead.get("lead_id", ""))
        if not outcome:
            continue
        rows.append(
            {
                "lead_id": lead.get("lead_id", ""),
                "person_score": float(lead.get("person_score", 0) or 0),
                "opportunity_created": _truth(outcome.get("opportunity_created", "")),
                "closed_won": _truth(outcome.get("closed_won", "")),
            }
        )
    if not rows:
        raise ValueError("No overlapping lead_id values between scores and outcomes")

    rows.sort(key=lambda row: (-row["person_score"], row["lead_id"]))
    total = len(rows)
    positives = sum(1 for row in rows if row["opportunity_created"])
    base_rate = positives / total if total else 0.0

    band_stats = []
    grouped: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        grouped[_band(row["person_score"])].append(row)
    for _low, _high, label in BANDS:
        members = grouped.get(label, [])
        converted = sum(1 for row in members if row["opportunity_created"])
        won = sum(1 for row in members if row["closed_won"])
        rate = converted / len(members) if members else 0.0
        lift = (rate / base_rate) if base_rate else 0.0
        band_stats.append(
            {
                "band": label,
                "leads": len(members),
                "opportunities": converted,
                "closed_won": won,
                "conversion_rate": round(rate, 4),
                "lift": round(lift, 3),
            }
        )

    gains = []
    captured = 0
    for index, row in enumerate(rows, 1):
        if row["opportunity_created"]:
            captured += 1
        if index == total or index % max(total // 10, 1) == 0:
            gains.append(
                {
                    "depth_pct": round(index / total * 100, 1),
                    "gain_pct": round((captured / positives * 100) if positives else 0.0, 1),
                    "random_pct": round(index / total * 100, 1),
                }
            )

    def metrics_at(threshold: float) -> dict:
        tp = fp = fn = tn = 0
        for row in rows:
            predicted = row["person_score"] >= threshold
            actual = row["opportunity_created"]
            if predicted and actual:
                tp += 1
            elif predicted and not actual:
                fp += 1
            elif not predicted and actual:
                fn += 1
            else:
                tn += 1
        precision = tp / (tp + fp) if (tp + fp) else 0.0
        recall = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
        return {
            "threshold": threshold,
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "tn": tn,
        }

    current = metrics_at(mql_threshold)
    sweep = [metrics_at(threshold) for threshold in range(35, 86, 5)]
    precise = [item for item in sweep if item["precision"] >= 0.75]
    pool = precise or sweep
    recommended = max(pool, key=lambda item: (item["f1"], item["precision"], item["threshold"]))

    calibration = []
    for item in band_stats:
        calibration.append(
            {
                "band": item["band"],
                "observed_conversion": item["conversion_rate"],
                "note": "observed synthetic conversion in this score band",
            }
        )

    return {
        "synthetic": True,
        "disclaimer": "Synthetic backtest. Not real pipeline, conversion, or revenue.",
        "leads_evaluated": total,
        "opportunity_base_rate": round(base_rate, 4),
        "bands": band_stats,
        "gains": gains,
        "mql_threshold": mql_threshold,
        "mql_metrics": current,
        "threshold_sweep": sweep,
        "recommended_threshold": recommended,
        "calibration": calibration,
        "calibration_notes": [
            "Person scores are ranking scores, not probabilities.",
            "A score of 70 does not mean a 70 percent chance of opportunity creation.",
            "Use score bands and observed conversion to judge whether the ranking is useful.",
            "If higher bands do not convert better than lower bands, retune fit or engagement weights.",
            "Threshold choice is a capacity decision: higher precision usually lowers recall.",
        "The recommended threshold prefers F1 among cuts that keep precision at or above 0.75.",
        ],
    }


def render_backtest_text(result: dict) -> str:
    """Render the synthetic backtest as plain text."""
    lines = [
        "SCORING BACKTEST",
        result["disclaimer"],
        f"Leads evaluated: {result['leads_evaluated']}",
        f"Opportunity base rate: {round(float(result['opportunity_base_rate']) * 100, 1)}%",
        "",
        "Conversion by score band",
    ]
    for band in result["bands"]:
        lines.append(
            f"  {band['band']}: n={band['leads']} opp={band['opportunities']} "
            f"won={band['closed_won']} rate={round(float(band['conversion_rate']) * 100, 1)}% "
            f"lift={round(float(band['lift']), 2)}"
        )
    metrics = result["mql_metrics"]
    rec = result["recommended_threshold"]
    lines += [
        "",
        f"MQL threshold {result['mql_threshold']}: "
        f"precision={round(float(metrics['precision']) * 100, 1)}% "
        f"recall={round(float(metrics['recall']) * 100, 1)}% f1={metrics['f1']}",
        f"Recommended threshold by F1: {rec['threshold']} "
        f"(precision={round(float(rec['precision']) * 100, 1)}% "
        f"recall={round(float(rec['recall']) * 100, 1)}% f1={rec['f1']})",
        "",
        "Calibration notes",
    ]
    for note in result["calibration_notes"]:
        lines.append(f"  - {note}")
    lines.append("")
    return "\n".join(lines)


def write_backtest_outputs(result: dict, output_dir: str | Path) -> None:
    """Write backtest CSV and text outputs."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    write_csv(
        output_dir / "backtest_bands.csv",
        result["bands"],
        ["band", "leads", "opportunities", "closed_won", "conversion_rate", "lift"],
    )
    (output_dir / "backtest_report.txt").write_text(render_backtest_text(result), encoding="utf-8")
