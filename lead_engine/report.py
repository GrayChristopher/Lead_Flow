"""Self-contained HTML dashboard with inline SVG charts. No server required."""

from __future__ import annotations

from collections import Counter
from html import escape
from pathlib import Path

PALETTE = {
    "navy": "#16324f",
    "blue": "#2f6fed",
    "teal": "#1f8a70",
    "gold": "#c4841d",
    "purple": "#5b4b8a",
    "slate": "#5b6b7c",
    "bg": "#f4f7fb",
    "card": "#ffffff",
    "line": "#d7e0ea",
    "text": "#1b2838",
}
CHART_FONT = 12
CHART_WIDTH = 640


def _fmt_number(value: float, digits: int = 0) -> str:
    """Format a chart or table number with fixed rounding."""
    if digits == 0:
        return f"{int(round(value)):,}"
    return f"{value:,.{digits}f}"


def _svg_bars(
    title: str,
    pairs: list[tuple[str, float]],
    color: str,
    x_label: str,
    y_label: str,
    value_digits: int = 0,
) -> str:
    """Render a horizontal bar chart with a shared type scale."""
    width = CHART_WIDTH
    left = 148
    top = 34
    bar_h = 18
    gap = 12
    max_value = max((value for _label, value in pairs), default=1) or 1
    rows = [
        f'<text x="8" y="16" font-size="{CHART_FONT}" fill="{PALETTE["slate"]}">{escape(y_label)}</text>',
        (
            f'<text x="{width - 8}" y="16" font-size="{CHART_FONT}" fill="{PALETTE["slate"]}" '
            f'text-anchor="end">{escape(x_label)}</text>'
        ),
    ]
    for index, (label, value) in enumerate(pairs):
        y = top + index * (bar_h + gap)
        bar_w = int((width - left - 72) * (value / max_value))
        display = _fmt_number(value, value_digits)
        rows.append(
            f'<text x="8" y="{y + 13}" font-size="{CHART_FONT}" fill="{PALETTE["text"]}">{escape(str(label))}</text>'
            f'<rect x="{left}" y="{y}" width="{bar_w}" height="{bar_h}" rx="4" fill="{color}"></rect>'
            f'<text x="{left + bar_w + 8}" y="{y + 13}" font-size="{CHART_FONT}" fill="{PALETTE["text"]}">{display}</text>'
        )
    svg_h = top + max(len(pairs), 1) * (bar_h + gap) + 12
    return (
        f'<section class="card"><h2>{escape(title)}</h2>'
        f'<svg viewBox="0 0 {width} {svg_h}" width="100%" role="img" aria-label="{escape(title)}">'
        + "".join(rows)
        + "</svg></section>"
    )


def _svg_line(title: str, points: list[tuple[float, float]], color: str) -> str:
    """Render the cumulative gains chart with percent ticks on both axes."""
    width, height = CHART_WIDTH, 300
    pad_l, pad_r, pad_t, pad_b = 68, 20, 28, 48
    if not points:
        return f'<section class="card"><h2>{escape(title)}</h2><p>No points</p></section>'
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    min_x, max_x = 0.0, max(max(xs), 100.0)
    min_y, max_y = 0.0, max(max(ys), 100.0)
    coords = []
    for x, y in points:
        px = pad_l + (width - pad_l - pad_r) * ((x - min_x) / ((max_x - min_x) or 1))
        py = height - pad_b - (height - pad_t - pad_b) * ((y - min_y) / ((max_y - min_y) or 1))
        coords.append(f"{px:.1f},{py:.1f}")
    random_line = f"{pad_l},{height - pad_b} {width - pad_r},{pad_t}"
    ticks = []
    for pct in (0, 25, 50, 75, 100):
        x = pad_l + (width - pad_l - pad_r) * (pct / 100.0)
        y = height - pad_b - (height - pad_t - pad_b) * (pct / 100.0)
        ticks.append(
            f'<line x1="{x:.1f}" y1="{height - pad_b}" x2="{x:.1f}" y2="{height - pad_b + 4}" '
            f'stroke="{PALETTE["slate"]}"></line>'
            f'<text x="{x:.1f}" y="{height - pad_b + 16}" font-size="{CHART_FONT}" '
            f'fill="{PALETTE["slate"]}" text-anchor="middle">{pct}%</text>'
            f'<line x1="{pad_l - 4}" y1="{y:.1f}" x2="{pad_l}" y2="{y:.1f}" stroke="{PALETTE["slate"]}"></line>'
            f'<text x="{pad_l - 8}" y="{y + 4:.1f}" font-size="{CHART_FONT}" '
            f'fill="{PALETTE["slate"]}" text-anchor="end">{pct}%</text>'
        )
    axis = (
        f'<line x1="{pad_l}" y1="{height - pad_b}" x2="{width - pad_r}" y2="{height - pad_b}" '
        f'stroke="{PALETTE["line"]}"></line>'
        f'<line x1="{pad_l}" y1="{pad_t}" x2="{pad_l}" y2="{height - pad_b}" stroke="{PALETTE["line"]}"></line>'
        f'<text x="{(pad_l + width - pad_r) / 2}" y="{height - 10}" font-size="{CHART_FONT}" '
        f'fill="{PALETTE["slate"]}" text-anchor="middle">Share of ranked leads</text>'
        f'<text x="18" y="{height / 2}" font-size="{CHART_FONT}" fill="{PALETTE["slate"]}" '
        f'text-anchor="middle" transform="rotate(-90 18 {height / 2})">Opportunities captured</text>'
        + "".join(ticks)
    )
    return (
        f'<section class="card"><h2>{escape(title)}</h2>'
        f'<svg viewBox="0 0 {width} {height}" width="100%" role="img" aria-label="{escape(title)}">'
        + axis
        + f'<polyline fill="none" stroke="#9aa8b5" stroke-dasharray="4 4" points="{random_line}"></polyline>'
        + f'<polyline fill="none" stroke="{color}" stroke-width="3" points="{" ".join(coords)}"></polyline>'
        + f'<text x="{pad_l}" y="18" font-size="{CHART_FONT}" fill="{PALETTE["slate"]}">'
        + "Model gains versus random ranking</text>"
        + "</svg></section>"
    )


def _kpi(label: str, value: str, note: str = "") -> str:
    note_html = f'<div class="kpi-note">{escape(note)}</div>' if note else ""
    return (
        f'<div class="kpi"><div class="kpi-label">{escape(label)}</div>'
        f'<div class="kpi-value">{escape(value)}</div>{note_html}</div>'
    )


def _explanation_tables(example: dict) -> str:
    if not example:
        return "<p>No lead explanation available.</p>"
    fit_rows = "".join(
        "<tr>"
        f"<td>{escape(str(item.get('rule', '')))}</td>"
        f"<td>{escape(str(item.get('value', '')))}</td>"
        f"<td>{escape(str(item.get('points', '')))}</td>"
        f"<td>{escape(str(item.get('reason', '')))}</td>"
        "</tr>"
        for item in example.get("fit_breakdown") or []
    )
    eng_rows = "".join(
        "<tr>"
        f"<td>{escape(str(item.get('rule', '')))}</td>"
        f"<td>{escape(_fmt_number(float(item.get('points') or 0), 2))}</td>"
        f"<td>{escape(str(item.get('reason', '')))}</td>"
        "</tr>"
        for item in example.get("engagement_breakdown") or []
    )
    trace = "".join(f"<li>{escape(str(step))}</li>" for step in example.get("routing_trace") or [])
    score = example.get("person_score", "")
    try:
        score_label = _fmt_number(float(score), 2)
    except (TypeError, ValueError):
        score_label = str(score)
    return f"""
    <div class="lead-head">
      <div><strong>{escape(str(example.get("lead_id", "")))}</strong> {escape(str(example.get("company_name", "")))}</div>
      <div>Score {escape(score_label)} | {escape(str(example.get("lifecycle_stage", "")))}</div>
      <div>{escape(str(example.get("assigned_owner") or example.get("assigned_queue") or ""))}</div>
    </div>
    <p class="note">{escape(str(example.get("stage_reason", "")))}</p>
    <h3>Fit breakdown</h3>
    <table><thead><tr><th>Rule</th><th>Value</th><th>Points</th><th>Reason</th></tr></thead><tbody>{fit_rows}</tbody></table>
    <h3>Engagement breakdown</h3>
    <table><thead><tr><th>Activity</th><th>Points</th><th>Reason</th></tr></thead><tbody>{eng_rows}</tbody></table>
    <h3>Routing trace</h3>
    <ol>{trace}</ol>
    """


def render_html_report(
    leads: list[dict],
    accounts: list[dict],
    explanations: list[dict],
    backtest: dict | None,
    simulation: dict | None,
    summary: str,
) -> str:
    """Build the static RevOps dashboard HTML."""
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
    load = Counter(lead.get("assigned_owner") or lead.get("assigned_queue") or "unassigned" for lead in leads)
    load_pairs = [(name, float(count)) for name, count in load.most_common()]
    sla = Counter(lead.get("sla_status", "n/a") for lead in leads)
    sla_pairs = [(name, float(count)) for name, count in sla.most_common()]

    mqa_count = sum(1 for account in accounts if account.get("account_stage") == "MQA")
    top_lift = 0.0
    if backtest and backtest.get("bands"):
        top_lift = float(backtest["bands"][-1].get("lift", 0) or 0)
    median_speed = int(simulation.get("median_speed_to_lead_minutes", 0)) if simulation else 0
    attainment = simulation.get("sla_attainment_pct", 0) if simulation else 0

    kpis = "".join(
        [
            _kpi("Leads processed", str(len(leads)), "Synthetic snapshot"),
            _kpi("MQLs", str(stages.get("MQL", 0))),
            _kpi("MQA accounts", str(mqa_count)),
            _kpi("SALs", str(stages.get("SAL", 0))),
            _kpi("Median speed-to-lead", f"{median_speed} min", "Inbound-day clock"),
            _kpi("SLA attainment", f"{attainment}%", "Inbound-day clock"),
            _kpi("Top-band lift", f"{top_lift:.2f}x", "Synthetic backtest"),
        ]
    )

    lift_html = ""
    if backtest:
        lift_pairs = [(band["band"], float(band["lift"])) for band in backtest.get("bands", [])]
        gains = [(item["depth_pct"], item["gain_pct"]) for item in backtest.get("gains", [])]
        lift_html = (
            '<div class="grid">'
            + _svg_bars(
                "Lift by score band (synthetic)",
                lift_pairs,
                PALETTE["teal"],
                "Lift vs base rate",
                "Score band",
                2,
            )
            + _svg_line("Cumulative gains chart (synthetic)", gains, PALETTE["gold"])
            + "</div>"
        )

    sim_html = ""
    if simulation:
        sim_html = f"""
        <section class="card">
          <h2>Inbound-day simulation (synthetic)</h2>
          <p class="note">{escape(str(simulation.get("clock_label", "")))}. This is not the snapshot SLA chart.</p>
          <div class="sim-grid">
            <div><span>Median speed-to-lead</span><strong>{int(simulation.get("median_speed_to_lead_minutes", 0))} min</strong></div>
            <div><span>Average speed-to-lead</span><strong>{int(simulation.get("avg_speed_to_lead_minutes", 0))} min</strong></div>
            <div><span>SLA attainment</span><strong>{simulation.get("sla_attainment_pct", 0)}%</strong></div>
            <div><span>SLA at risk</span><strong>{simulation.get("sla_at_risk_pct", 0)}%</strong></div>
            <div><span>SLA breach rate</span><strong>{simulation.get("sla_breach_rate_pct", 0)}%</strong></div>
            <div><span>SLA rescues</span><strong>{simulation.get("sla_rescued", 0)}</strong></div>
          </div>
        </section>
        """

    featured = next((item for item in explanations if item.get("lead_id") == "L-007"), None)
    if featured is None and explanations:
        featured = explanations[0]
    mqa = [account for account in accounts if account.get("account_stage") == "MQA"]
    mqa_rows = "".join(
        "<tr>"
        f"<td>{escape(str(account.get('account_id', '')))}</td>"
        f"<td>{escape(str(account.get('account_name', '')))}</td>"
        f"<td>{_fmt_number(float(account.get('account_score', 0) or 0), 1)}</td>"
        f"<td>{escape(str(account.get('engaged_contact_count', '')))}</td>"
        "</tr>"
        for account in mqa
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Lead Scoring and Routing Report</title>
  <style>
    :root {{
      --navy: {PALETTE["navy"]};
      --blue: {PALETTE["blue"]};
      --bg: {PALETTE["bg"]};
      --card: {PALETTE["card"]};
      --line: {PALETTE["line"]};
      --text: {PALETTE["text"]};
      --slate: {PALETTE["slate"]};
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: "Segoe UI", "Helvetica Neue", Arial, sans-serif;
      font-size: 14px;
      line-height: 1.45;
      color: var(--text);
      background: var(--bg);
    }}
    .banner {{
      background: var(--navy);
      color: white;
      padding: 28px 36px 20px;
    }}
    .banner h1 {{ margin: 0 0 8px; font-size: 28px; font-weight: 650; }}
    .banner p {{ margin: 0; color: #d5e2f0; }}
    main {{ padding: 24px 36px 24px; }}
    .kpis {{
      display: grid;
      grid-template-columns: repeat(7, minmax(0, 1fr));
      gap: 12px;
      margin-bottom: 16px;
    }}
    .kpi, .card {{
      background: var(--card);
      border: 1px solid var(--line);
      border-radius: 12px;
      padding: 16px;
    }}
    .kpi-label {{ color: var(--slate); font-size: 12px; text-transform: uppercase; letter-spacing: 0.04em; }}
    .kpi-value {{ font-size: 26px; font-weight: 700; margin-top: 6px; }}
    .kpi-note {{ color: var(--slate); font-size: 12px; margin-top: 4px; }}
    h2 {{ margin: 0 0 12px; font-size: 16px; }}
    h3 {{ margin: 16px 0 8px; font-size: 14px; }}
    .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-bottom: 16px; }}
    .card {{ margin-bottom: 16px; }}
    .grid .card {{ margin-bottom: 0; }}
    .note {{ color: var(--slate); }}
    table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
    th, td {{ text-align: left; padding: 8px 10px; border-bottom: 1px solid var(--line); vertical-align: top; }}
    th {{ color: var(--slate); font-weight: 600; }}
    .lead-head {{ display: flex; justify-content: space-between; gap: 12px; font-size: 14px; }}
    .sim-grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; }}
    .sim-grid span {{ display: block; color: var(--slate); font-size: 12px; }}
    .sim-grid strong {{ font-size: 20px; }}
    ol {{ margin: 0; padding-left: 20px; }}
    svg {{ display: block; width: 100%; height: auto; }}
    footer {{
      padding: 16px 36px 28px;
      color: var(--slate);
      font-size: 12px;
      border-top: 1px solid var(--line);
    }}
    @media (max-width: 1100px) {{
      .kpis {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
      .grid, .sim-grid, .lead-head {{ grid-template-columns: 1fr; display: grid; }}
      main, .banner, footer {{ padding-left: 16px; padding-right: 16px; }}
    }}
    @media print {{
      body {{ background: white; }}
      .banner {{ background: white; color: black; border-bottom: 1px solid #ccc; }}
      .banner p, .note, .kpi-label, .kpi-note, footer {{ color: #333; }}
      .card, .kpi {{ break-inside: avoid; box-shadow: none; }}
    }}
  </style>
</head>
<body>
  <div class="banner">
    <h1>Lead Scoring and Routing Report</h1>
    <p>Synthetic sample run. Figures are not real business results.</p>
  </div>
  <main>
    <div class="kpis">{kpis}</div>
    <div class="grid">
      {_svg_bars("Stage funnel", stage_pairs, PALETTE["blue"], "Lead count", "Lifecycle stage")}
      {_svg_bars("Score distribution", score_pairs, PALETTE["navy"], "Lead count", "Score band")}
    </div>
    {lift_html}
    <div class="grid">
      {_svg_bars("Rep and queue load", load_pairs, PALETTE["purple"], "Assigned records", "Owner or queue")}
      {_svg_bars("Snapshot SLA (hours open at as_of)", sla_pairs, PALETTE["gold"], "Lead count", "Snapshot status")}
    </div>
    <section class="card">
      <h2>How to read the two SLA clocks</h2>
      <p>Snapshot SLA measures how long each lead has been open at the as_of timestamp.
      Inbound-day SLA measures speed-to-lead: minutes from arrival to assignment during the simulated day.
      A lead can be snapshot-breached because it arrived earlier and still have been assigned quickly on the inbound clock.</p>
    </section>
    {sim_html}
    <section class="card">
      <h2>MQA accounts</h2>
      <table>
        <thead><tr><th>Account</th><th>Name</th><th>Score</th><th>Engaged contacts</th></tr></thead>
        <tbody>{mqa_rows or "<tr><td colspan='4'>none</td></tr>"}</tbody>
      </table>
    </section>
    <section class="card">
      <h2>Example lead explanation</h2>
      <p class="note">JSON explanations are still exported to lead_explanations.json. This table is the readable view.</p>
      {_explanation_tables(featured or {})}
    </section>
  </main>
  <footer>
    Synthetic sample run. Not real business results. Lead Scoring and Routing Engine v1.0.0.
    Snapshot SLA and inbound-day speed-to-lead are separate clocks.
  </footer>
</body>
</html>
"""


def write_html_report(path: str | Path, html: str) -> None:
    """Write the dashboard HTML to disk."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(html, encoding="utf-8")
