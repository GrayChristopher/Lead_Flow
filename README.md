# LeadFlow

Lead scoring and routing engine. Score, match, and route B2B demand with an audit trail Sales can inspect.

[![Tests](https://img.shields.io/badge/tests-54%20passing-brightgreen)](https://github.com/GrayChristopher/LeadFlow)
[![Coverage](https://img.shields.io/badge/coverage-95%25-brightgreen)](https://github.com/GrayChristopher/LeadFlow)
[![Python](https://img.shields.io/badge/python-3.10%2B-16324f)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-1f8a70)](LICENSE)
[![Ruff](https://img.shields.io/badge/lint-ruff-5b4b8a)](https://github.com/astral-sh/ruff)

![Dashboard hero](docs/report_hero.png)

Synthetic dashboard from the sample run: stage mix, score bands, lift, and owner load.

![Explainable routing for one lead](docs/lead_explanation.png)

L-007 at Helios Freight scores 77.61 from fit and decayed engagement, becomes SAL, and routes to Riley Okonkwo.

![MQA account rollups](docs/mqa_rollups.png)

Seven synthetic accounts clear the MQA score of 88 with at least two engaged contacts.

A config-driven revenue engine for Marketing Operations, Demand Gen, and RevOps. It scores leads, matches them to accounts, qualifies ABM accounts as MQAs, and routes sales-ready records with a written reason for every decision.

All records, conversion rates, lift figures, and SLA results in this repository are **synthetic**. They are not real business results.

## Why this exists

Most MQL debates are not about the threshold. They are about trust.

Sales asks why a record arrived, why it went to a given owner, and why it missed SLA. Marketing asks why a high-fit account never qualified because no single contact looked hot enough. RevOps asks what happens if the MQL cut moves from 55 to 62.

Those questions usually break in the same places:

- scoring lives in disconnected Marketo campaigns and Salesforce fields
- engagement never decays, so stale activity still looks current
- lead-to-account matching is inconsistent, so ABM rollups fail
- named accounts, territories, and round robin collide
- routing is a black box, so Sales stops trusting MQLs
- missing firmographics get guessed and quietly pollute fit
- threshold changes ship without a what-if on stage counts and owner load

This repo shows the operating model I use for that work: score with evidence, match without guessing, route with an audit trail, and judge the model against opportunity creation rather than vanity volume.

## Key features

- YAML scoring for fit, decayed engagement, and negative signals
- Domain matching with fuzzy company-name fallback
- Account rollups and MQA qualification
- Named-account, account-owner, territory, and round-robin routing
- Snapshot SLA and inbound-day speed-to-lead, reported as separate clocks
- Synthetic backtest: conversion by band, lift, gains, precision, recall
- JSON explanations and a static HTML dashboard
- What-if comparison before a config change
- Data-quality guardrails: required fields, duplicates, unknown stays unknown

## Architecture

```mermaid
flowchart TD
    A[Synthetic leads, accounts, activities] --> B[Data quality guardrails]
    B --> C[Lead-to-account matching]
    C --> D[Fit, engagement decay, negative scoring]
    D --> E[Account rollup and MQA]
    E --> F[Lifecycle stages]
    F --> G[Routing and SLA]
    G --> H[JSON explanations and HTML dashboard]
    D --> I[Synthetic historical backtest]
    G --> J[Inbound-day simulation]
    K[YAML configs] --> D
    K --> G
    L[What-if config] --> M[Stage and routing delta]
```

## Quickstart

```bash
pip install -r requirements.txt
python -m lead_engine generate
python -m lead_engine run
```

The repo already includes synthetic CSVs, so `generate` is optional on a first run.

## Sample CLI output

```text
Leads processed: 48
MQA accounts: 7
SAL: 5 | MQA: 21 | MQL: 5 | Raw: 17
Snapshot SLA: on_track 23 | at_risk 3 | breached 5 | n/a 17
Inbound-day median speed-to-lead: 5 min
Inbound-day SLA attainment: 100.0%
Inbound-day SLA rescues: 2
```

Full synthetic outputs are committed under `examples/`.

## Scoring model

| Layer | What it measures | Unknown handling |
| --- | --- | --- |
| Fit | Industry, employee band, revenue band, region, seniority, persona | Scores 0 and stays unknown |
| Engagement | Web, content, webinar, event, demo, intent, with half-life decay | Missing timestamps withhold points |
| Negative | Competitor, personal email, unsubscribe, bounce, student or job seeker | Applied only when the signal is present |
| Stage | Raw, MQL, MQA, SAL | DQ review holds the record at Raw |

MQL requires both the person-score threshold and a minimum fit floor. Engagement alone does not create an MQL.

## Routing logic

1. Data-quality review
2. Raw to nurture, unless a named account or account owner exists
3. Named-account override
4. Account owner when the lead matched an owned account
5. Territory hierarchy: region and segment, then region only
6. Round robin with capacity, availability, and working hours
7. Fallback queue
8. SLA re-route for non-named assignments that are already breached

## SLA definitions

| Clock | What it measures | Where it appears |
| --- | --- | --- |
| Snapshot SLA | Hours open at the as_of timestamp | Dashboard snapshot chart |
| Inbound-day SLA | Minutes from arrival to assignment | Simulation KPIs |

A lead can be snapshot-breached because it arrived earlier and still have been assigned quickly on the inbound clock.

Default synthetic SLAs: SAL 4 hours, MQA 8 hours, MQL 24 hours. Raw has no sales SLA.

## Production mapping

This prototype does not call a live CRM. The mapping notes live in `docs/production_mapping.md`.

| Engine layer | Marketo | Salesforce | HubSpot |
| --- | --- | --- | --- |
| Fit and engagement | Scoring programs and smart campaigns | Lead score fields | Contact score and properties |
| Lifecycle | Lead status campaigns | Lead Status | Lifecycle stage |
| Matching and routing | CRM sync, then assignment | LeanData or assignment rules | Company association and workflows |
| Intent and MQA | Account programs | Account score and ABM stage | Company score and target accounts |

## Design decisions and tradeoffs

- **Unknown stays unknown.** Missing industry is not treated as a poor fit, and it is not inferred from a domain.
- **Scores are ranking scores, not probabilities.** The backtest reports observed synthetic conversion by band.
- **Account context matters.** Several mid-funnel contacts can qualify an MQA even when no single lead is a classic MQL.
- **Named owners are preserved on SLA breach.** Non-named assignments can re-route.
- **Two SLA clocks stay separate.** Mixing open-age with speed-to-lead produces a false operations story.
- **What-if before deploy.** Threshold changes should show stage and owner deltas first.

## Roadmap

- Persist round-robin state across runs
- Add HubSpot and Salesforce mock connectors with fixture payloads
- Track first-touch timestamps separately from assignment time
- Add a calibration curve once a larger synthetic history exists
- Publish the dashboard as a static GitHub Pages artifact

## Repository structure

```text
LeadFlow/
  README.md
  LICENSE
  CONTRIBUTING.md
  CHANGELOG.md
  Makefile
  pyproject.toml
  config/
  data/
  docs/
  examples/
  lead_engine/
  tests/
```

## License

MIT. See `LICENSE`.
