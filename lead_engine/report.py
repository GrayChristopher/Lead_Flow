"""Self-contained HTML report with inline SVG charts. No server required."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path


def _svg_bars(title: str, pairs: list[tuple[str, float]], color: str = "#1f4e79") -> str:
    width = 640
    height = 220
    left = 120
    top = 28
    bar_h = 18
    gap = 10
    max_value = max((value for _label, value in pairs), default=1) or 1
    rows = []
    for index, (label, value) in enumerate(pairs):
        y = top + index * (bar_h + gap)
        bar_w = int((width - left - 70) * (value / max_value))
        rows.append(
            f'<text x="8" y="{y + 13}" font-size="12" fill="#223">{label}</text>'
            f'<rect x="{left}" y="{y}" width="{bar_w}" height="{bar_h}" fill="{color}"></rect>'
            f'<text x="{left + bar_w + 6}" y="{y + 13}" font-size="12" fill="#223">{value}</text>'
        )
    svg_h = max(height, top + len(pairs) * (bar_h + gap) + 10)
    return (
        f'<section><h2>{title}</h2>'
        f'<svg viewBox="0 0 {width} {svg_h}" width="100%" role="img" aria-label="{title}">'
        + "".join(rows)
        + "</svg></section>"
    )


def _svg_line(title: str, points: list[tuple[float, float]], color: str = "#b85c38") -> str:
    width, height = 640, 240
    pad = 36
    if not points:
        return f"<section><h2>{title}</h2><p>No points</p></section>"
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    min_x, max_x = min(xs), max(xs) or 1
    min_y, max_y = 0, max(max(ys), 100)
    coords = []
    for x, y in points:
        px = pad + (width - 2 * pad) * ((x - min_x) / ((max_x - min_x) or 1))
        py = height - pad - (height - 2 * pad) * ((y - min_y) / ((max_y - min_y) or 1))
        coords.append(f"{px:.1f},{py:.1f}")
    random_line = f"{pad},{height - pad} {width - pad},{pad}"
    return (
        f'<section><h2>{title}</h2>'
        f'<svg viewBox="0 0 {width} {height}" width="100%" role="img" aria-label="{title}">'
        f'<polyline fill="none" stroke="#9aa" stroke-dasharray="4 4" points="{random_line}"></polyline>'
        f'<polyline fill="none" stroke="{color}" stroke-width="3" points="{" ".join(coords)}"></polyline>'
        f'<text x="{pad}" y="18" font-size="12">Gains vs random</text>'
        f"</svg></section>"
    )


def render_html_report(
    leads: list[dict],
    accounts: list[dict],
    explanations: list[dict],
    backtest: dict | None,
    simulation: dict | None,
    summary: str,
) -> str:
    stages = Counter(lead.get("lifecycle_stage", "Raw") for lead in leads)
    stage_pairs = [(stage, float(stages.get(stage, 0))) for stage in ("Raw", "MQL", "MQA", "SAL")]
    buckets = Counter()
    for lead in leads:
        score = float(lead.get("person_score", 0) or 0)
        if score < 40:
            buckets["0-39"] += 1
        elif score < 55:
            buckets["40-54"] += 1
        elif score < 75:
            buckets["55-74"] += 1
        else:
            buckets["75+"] += 1
    score_pairs = [(label, float(buckets.get(label, 0))) for label in ("0-39", "40-54", "55-74", "75+")]
    load = Counter(
        lead.get("assigned_owner") or lead.get("assigned_queue") or "unassigned" for lead in leads
    )
    load_pairs = [(name, float(count)) for name, count in load.most_common()]
    sla = Counter(lead.get("sla_status", "n/a") for lead in leads)
    sla_pairs = [(name, float(count)) for name, count in sla.most_common()]

    lift_html = ""
    if backtest:
        lift_pairs = [(band["band"], float(band["lift"])) for band in backtest.get("bands", [])]
        gains = [(item["depth_pct"], item["gain_pct"]) for item in backtest.get("gains", [])]
        lift_html = _svg_bars("Lift by score band (synthetic)", lift_pairs, "#2f6f4e")
        lift_html += _svg_line("Cumulative gains chart (synthetic)", gains)

    sim_html = ""
    if simulation:
        sim_html = (
            "<section><h2>Inbound day simulation (synthetic)</h2>"
            f"<p>Average speed-to-lead: {simulation.get('avg_speed_to_lead_minutes')} minutes. "
            f"SLA breach rate: {simulation.get('sla_breach_rate')}. "
            f"Load imbalance: {simulation.get('load_imbalance')}.</p></section>"
        )

    example = explanations[0] if explanations else {}
    example_json = json.dumps(example, indent=2)
    mqa = [account for account in accounts if account.get("account_stage") == "MQA"]
    mqa_items = "".join(
        f"<li>{account.get('account_id')} {account.get('account_name')}: "
        f"{account.get('account_score')} ({account.get('account_stage_reason')})</li>"
        for account in mqa
    )

    summary_short = "\n".join(summary.splitlines()[:28])
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Lead Scoring and Routing Report</title>
  <style>
    body {{ font-family: Georgia, serif; margin: 32px; color: #1b1b1b; background: #f7f4ef; }}
    h1, h2 {{ font-family: Arial, sans-serif; }}
    .banner {{ background: #1f4e79; color: white; padding: 16px 20px; }}
    section {{ background: white; padding: 16px 20px; margin: 16px 0; border: 1px solid #ddd; }}
    pre {{ white-space: pre-wrap; background: #f3f3f3; padding: 12px; }}
    .note {{ color: #444; }}
    .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }}
  </style>
</head>
<body>
  <div class="banner">
    <h1>Lead Scoring and Routing Report</h1>
    <p>Synthetic sample run. Figures are not real business results.</p>
  </div>
  <div class="grid">
    {_svg_bars("Stage funnel", stage_pairs)}
    {_svg_bars("Score distribution", score_pairs, "#3d5a80")}
  </div>
  {lift_html}
  <div class="grid">
    {_svg_bars("Rep and queue load", load_pairs, "#6b4c7a")}
    {_svg_bars("SLA status", sla_pairs, "#8a5a00")}
  </div>
  {sim_html}
  <section>
    <h2>MQA accounts</h2>
    <ul>{mqa_items or "<li>none</li>"}</ul>
  </section>
  <section>
    <h2>Example lead explanation</h2>
    <p class="note">Each scored lead has a fit, engagement, negative, and routing trace.</p>
    <pre>{example_json}</pre>
  </section>
  <section>
    <h2>Run summary</h2>
    <pre>{summary_short}</pre>
  </section>
</body>
</html>
"""


def write_html_report(path: str | Path, html: str) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(html, encoding="utf-8")
