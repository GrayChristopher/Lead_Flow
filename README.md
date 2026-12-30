# Lead Scoring and Routing Engine

A config-driven revenue engine for scoring B2B leads, matching them to accounts, qualifying ABM accounts as MQAs, and routing sales-ready records with an explainable audit trail.

The system is built around one operating rule: **Marketing and Sales should be able to see why a record moved**. Scores are judged against synthetic downstream outcomes. Routing decisions keep a trace. Unknown data stays unknown.

[![tests](https://github.com/GrayChristopher/lead-scoring-routing-engine/actions/workflows/tests.yml/badge.svg)](https://github.com/GrayChristopher/lead-scoring-routing-engine/actions/workflows/tests.yml)

This repository uses **synthetic sample data** generated with a fixed seed. Conversion rates, lift, SLA figures, and pipeline counts below are not real business results.

## Why I Built This

Most MQL arguments are not really about the number 55 or 70.

They are about trust:

```text
Who is this person?
Do they match the ICP?
Is the engagement recent or stale?
Which account do they belong to?
Why did this record go to this owner?
Did we hit speed-to-lead?
Would this threshold change flood Sales or starve them?
```

In production, those questions usually break in familiar ways:

- scoring models drift across Marketo programs and Salesforce fields
- engagement never decays, so last quarter's webinar still looks hot
- lead-to-account matching is inconsistent, so ABM accounts never roll up
- named accounts, territories, and round-robin rules collide
- routing is a black box, so Sales stops trusting MQLs
- SLA clocks exist on a slide and nowhere in the assignment path
- missing firmographics get guessed, which quietly pollutes fit
- threshold changes ship without a what-if on stage counts and owner load

I built this to show the operating model I use for Marketing Operations, Demand Gen, and GTM systems work: score with evidence, match with discipline, route with an audit trail, and backtest the model against opportunity creation rather than vanity volume.

## Architecture

```mermaid
flowchart TD
    A[Synthetic leads, accounts, activities] --> B[Data quality guardrails]
    B --> C[Lead-to-account matching]
    C --> D[Fit, engagement decay, negative scoring]
    D --> E[Account rollup and MQA]
    E --> F[Lifecycle stages]
    F --> G[Routing: named, account owner, territory, SLA]
    G --> H[JSON explanations and HTML report]
    D --> I[Synthetic historical backtest]
    G --> J[Inbound-day simulation]
    K[YAML configs] --> B
    K --> D
    K --> G
    L[What-if config] --> M[Stage and routing delta]
```

```text
Synthetic inputs
      |
      v
Quality -> Match -> Score -> Account rollup -> Stage -> Route
      |                                         |
      +--> Backtest against synthetic outcomes  +--> SLA, load, audit trail
```

## How Scoring Works

Scoring lives in `config/scoring.yaml`.

### Fit

Fit uses industry, employee band, revenue band, region, seniority, and persona.

If a field is blank or unknown, that dimension scores **0**. The engine does not infer industry from a domain and does not copy account firmographics onto the lead.

### Engagement and decay

Web visits, content, webinars, events, demo requests, and intent-style activity contribute points. Each activity type has a half-life. Missing timestamps withhold points rather than treating the activity as fresh.

### Negative scoring

Competitor domains, personal email, unsubscribes, bounces, and student or job-seeker signals subtract points.

### Lifecycle stages

| Stage | Meaning |
| --- | --- |
| Raw | Below threshold, held for nurture, or blocked by data-quality review |
| MQL | Person score and minimum fit both clear the MQL bar |
| MQA | Account is marketing-qualified and the person meets the MQA floor |
| SAL | Person score and fit clear the sales-accepted bar |

MQL is not awarded on engagement alone. A high-activity record with weak fit stays Raw.

## Matching, Rollup, and Routing

Lead-to-account matching uses normalized domain first, then fuzzy company name. Personal email domains never match by domain. Ambiguous matches stay unmatched.

Account score is account fit, plus capped engagement from matched leads, plus decayed intent, plus a buying-committee bonus. An account becomes MQA when the score and engaged-contact floor are both met.

Routing order:

1. Data-quality review
2. Raw to nurture, unless a named account or account owner exists
3. Named-account override
4. Account owner when the lead matched an owned account
5. Territory hierarchy: region and segment, then region only
6. Round-robin with capacity, availability, and working hours
7. Fallback queue
8. SLA re-route when a non-named assignment is already breached

## Worked Example

This walkthrough follows synthetic lead `L-007` from the sample run.

**Input**

- Email domain: `helios-freight.example`
- Company: Helios Freight
- Title: Director-level Champion in NA
- Account: `ACC-002`, named owner Riley Okonkwo

**Match**

```text
normalized domain helios-freight.example
match_method = domain
account_id = ACC-002
```

**Score breakdown**

| Rule | Value | Points |
| --- | --- | ---: |
| industry | Logistics | 8 |
| employee_band | 1001-5000 | 12 |
| revenue_band | 1B+ | 9 |
| region | NA | 6 |
| seniority | Director | 7 |
| persona | Champion | 6 |
| Fit total | | 48 |
| Engagement after decay and caps | demo, event, residual web | 29.61 |
| Negative | none | 0 |
| Person score | | 77.61 |

**Stage**

```text
person score 77.61 >= SAL threshold 75.0 and fit 48.0 >= 18.0
lifecycle_stage = SAL
```

**Account rollup**

Helios Freight rolls up to account score 106.42 with 3 engaged contacts, so the account is MQA. `L-007` is already SAL, so the person stage stays SAL.

**Routing trace**

```text
named-account override for ACC-002: Riley Okonkwo (Named enterprise account, East)
Riley Okonkwo is eligible
Snapshot SLA: 6.2h open vs 4.0h SLA for SAL -> breached
```

Named-account ownership is preserved on snapshot SLA breach. Non-named assignments can re-route. Synthetic lead `L-039` shows that path: personal email, fuzzy match to Cobalt Ledger, MQA floor met, then SLA re-route from Sam Ortiz to Casey Nguyen.

Two SLA clocks are reported separately:

- **Snapshot SLA** measures hours open at the as_of timestamp. In the sample run, most sales-ready leads are on track, a few are at risk, and a minority are breached.
- **Inbound-day SLA** measures speed-to-lead: minutes from arrival to assignment during the simulated day. That clock is the one used for median speed-to-lead and SLA attainment.

Unknown values stay visible. Synthetic lead `L-001` has unknown employee and revenue bands. Those dimensions score 0 and are listed as unknown. They are not filled from the account.

## Backtest

The model is scored against a synthetic historical book of 240 leads with noisy opportunity and closed-won outcomes.

```text
Leads evaluated: 240
Opportunity base rate: 48.8%

Conversion by score band
  0-39:  rate=9.0%   lift=0.18
  40-54: rate=56.6%  lift=1.16
  55-74: rate=84.8%  lift=1.74
  75+:   rate=100.0% lift=2.05

MQL threshold 55.0: precision=85.7% recall=46.2% f1=0.6
Recommended threshold with precision floor 0.75: 45
```

These figures are synthetic. They exist to show the evaluation method.

Calibration notes:

- Person scores are ranking scores, not probabilities.
- A score of 70 does not mean a 70 percent chance of opportunity creation.
- Higher bands should convert better than lower bands. If they do not, retune weights.
- Threshold choice is a capacity decision. The current MQL cut of 55 favors precision. A lower cut raises recall and Sales load.

## Report Screenshots

The pipeline writes a self-contained HTML report with stage, score, lift, load, and SLA charts.

![HTML report overview with stage funnel, score distribution, lift, and gains](docs/report_overview.png)

![HTML report charts for routing load, SLA, simulation, and MQA accounts](docs/report_charts.png)

## Production Mapping

Full mapping lives in `docs/production_mapping.md`. Example field names live in `config/field_mapping.yaml`. Mock CRM payloads are written to `output/mock_crm_payloads.json`. No live API calls are made.

| Engine layer | Production home |
| --- | --- |
| Fit, engagement, decay, negative score | Marketo scoring programs and smart campaigns |
| Lifecycle stages | Marketo / Salesforce lead status |
| Lead-to-account matching | Salesforce plus LeanData matching |
| Named accounts, territories, round robin, SLA | LeanData flows and Salesforce queues |
| Intent and MQA | Demandbase or 6sense on the account |
| What-if and audit trail | RevOps change management |

## Quickstart

```bash
pip install -r requirements.txt
python -m lead_engine generate
python -m lead_engine run
python -m lead_engine whatif
python -m pytest --cov=lead_engine --cov-report=term-missing
python -m ruff check .
```

Or:

```bash
make install
make all
```

`generate` rewrites the synthetic CSVs with seed `42`. The repo already includes those files.

Outputs land in `output/`:

- `scored_routed_leads.csv`
- `scored_accounts.csv`
- `lead_explanations.json`
- `report.html`
- `backtest_report.txt`
- `simulation_report.txt`
- `whatif_report.txt`
- `mock_crm_payloads.json`

## Sample Run

Synthetic operational snapshot:

```text
Leads processed: 48
Accounts processed: 18
MQA accounts: 7

Stage distribution
  SAL: 5
  MQA: 21
  MQL: 5
  Raw: 17

Routing rules
  account_owner: 23
  named_account: 11
  nurture: 7
  round_robin: 3
  sla_reroute: 2
  data_quality_review: 2

Snapshot SLA (hours open at as_of)
  on_track: 23
  n/a: 17
  breached: 5
  at_risk: 3
```

Synthetic inbound-day simulation:

```text
Median speed-to-lead: 5 min
Average speed-to-lead: 76 min
SLA attainment: 100.0%
SLA at risk: 3.2%
SLA breach rate: 0.0%
SLA rescues: 2
```

What-if example: raising the MQL threshold from 55 to 62 and the SAL threshold from 75 to 78 shifts SAL down by 2 and Raw up by 2 on this synthetic book. That is the point of the command. See the stage movement before changing production.

## Repository Structure

```text
lead-scoring-routing-engine/
  README.md
  Makefile
  pyproject.toml
  config/
  data/
  docs/
  lead_engine/
  tests/
  .github/workflows/tests.yml
```

## Design Principles

- **Unknown stays unknown.** The engine does not fabricate firmographics or accounts.
- **Scores must be explainable.** Every lead keeps a fit, engagement, and negative breakdown.
- **Routes must be explainable.** Every assignment keeps the rule and the reason.
- **Score against revenue, not vanity.** Backtest conversion, lift, precision, and recall.
- **Account context matters.** ABM qualification is an account decision, not only a person score.
- **Speed-to-lead is part of routing.** Capacity, hours, SLA, and re-route belong in the same system.
- **Config changes need a what-if.** Stage and owner deltas should be visible before deploy.
- **Prototype first, platform second.** The same rules can later sit in Marketo, Salesforce, LeanData, and Demandbase.

The goal is not to claim a perfect scoring model. It is to show a reproducible revenue-engine pattern: qualify with evidence, match without guessing, route with an audit trail, and keep Sales able to inspect the decision.
