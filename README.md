# Lead Scoring and Routing Engine

A lightweight, config-driven pipeline for scoring B2B leads, matching them to accounts, qualifying ABM accounts as MQAs, and routing sales-ready records with an explainable audit trail.

The prototype prioritizes **traceability and operational trust over black-box automation**. Unknown data is left unknown. Every score and every routing decision can be explained.

This repository uses **synthetic sample data** generated with a fixed seed. The numbers in the sample output are not real business results.

## Why I Built This

Most MQL debates are not really about the threshold.

They are about whether Marketing and Sales can see the same logic:

```text
Who is this person?
Do they match the ICP?
Is the engagement recent or stale?
Which account do they belong to?
Why did this record go to this owner?
Why did this record miss SLA?
```

In production, those questions usually break down in familiar ways:

- scoring models drift across Marketo programs and Salesforce fields
- speed-to-lead slips because routing is slow or opaque
- named accounts, territories, and round-robin rules collide
- sales stops trusting MQLs because the handoff cannot be audited
- missing firmographics get guessed, which quietly pollutes fit scores

This engine is a compact demonstration of how I would make those decisions explicit: config-driven scoring, account matching, ABM rollups, routing rules, SLA clocks, and data-quality guardrails.

## Pipeline

```text
Synthetic leads + accounts + activities
        ↓
Data quality guardrails
required fields, duplicates, unknown values
        ↓
Lead-to-account matching
domain normalization, fuzzy company-name fallback
        ↓
Lead scoring
fit + decayed engagement + negative scores
        ↓
Account rollup
buying-committee engagement + intent
        ↓
Lifecycle stages
Raw / MQL / MQA / SAL
        ↓
Routing
named account, territory, round-robin, SLA, fallback
        ↓
Scored output + summary report
```

## How Scoring Works

Scoring is defined in `config/scoring.yaml`.

### Fit

Fit uses firmographics and persona only:

- industry
- employee band
- revenue band
- region
- seniority
- persona

If a field is blank or unknown, that dimension scores **0**. The engine does not infer industry from a domain, and it does not copy account firmographics onto the lead.

### Engagement and decay

Behavioral points come from web visits, content, webinars, events, demo requests, and intent-style activity.

Each activity type has a half-life. A demo request from yesterday outranks a webinar from last quarter. If an activity timestamp is missing, the points are withheld rather than treated as fresh.

### Negative scoring

The model subtracts points for signals that should not become sales-ready demand:

- competitor domains
- personal email domains
- unsubscribes
- bounced email
- student or job-seeker signals

### Lifecycle stages

| Stage | Meaning |
| --- | --- |
| Raw | Below threshold, held for nurture, or blocked by data-quality review |
| MQL | Person score and minimum fit both clear the MQL bar |
| MQA | Account is marketing-qualified and the person meets the MQA floor |
| SAL | Person score and fit clear the sales-accepted bar |

MQL is not awarded on engagement alone. A high-activity record with weak fit stays Raw.

## Account Matching and MQA Rollup

Lead-to-account matching runs in this order:

1. normalized website or email domain
2. fuzzy company-name fallback when domain is personal, missing, or unmatched

Personal email domains never match by domain. Ambiguous matches stay unmatched. The engine does not invent an account.

Account score is:

```text
account fit
+ capped sum of matched-lead engagement
+ decayed account intent
+ buying-committee bonus
```

An account becomes **MQA** when the account score clears the MQA threshold and enough contacts are engaged. That is the ABM path: several mid-funnel people at one account can qualify the account even when no single lead is a classic MQL.

## How Routing Works

Routing is defined in `config/routing.yaml`.

Decision order:

1. data-quality review queue
2. Raw records to nurture, unless a named-account override applies
3. named-account ownership override
4. territory by region and segment
5. round-robin within the pod, honoring capacity caps
6. fallback queue when territory is missing or the pod is at capacity

Every routed row includes:

- assigned owner or queue
- rule that fired
- audit trail explaining why
- SLA status: on track, at risk, breached, unknown, or n/a

SLA clocks are measured against the snapshot `as_of` timestamp in the scoring config so the sample run is reproducible.

## How This Maps to Production Systems

This is a prototype, not a replacement for the production stack.

| Engine layer | Typical production home |
| --- | --- |
| Fit and engagement scoring | Marketo smart campaigns, score fields, interesting moments |
| Lifecycle stages | Marketo / Salesforce lead status and person-account lifecycle |
| Lead-to-account matching | Salesforce matching, LeanData matching graphs |
| Named accounts, territories, round-robin, fallback | LeanData routing, Salesforce assignment rules and queues |
| Intent and ABM account qualification | Demandbase intent, account scores, MQA programs |
| SLA timers | LeanData or Salesforce follow-up SLAs, speed-to-lead reporting |
| Audit trail | Campaign history, routing logs, RevOps QA |

The useful part is the operating model: keep scoring, matching, and routing deterministic, inspectable, and owned by Marketing Operations.

## Quickstart

```bash
pip install -r requirements.txt
python -m lead_engine generate
python -m lead_engine run
python -m pytest -q
```

`generate` rewrites the synthetic CSVs with seed `42`. The repo already includes those files, so `run` is enough for a first pass.

Outputs are written to `output/`:

- `scored_routed_leads.csv`
- `scored_accounts.csv`
- `summary_report.txt`

## Sample Output

The following summary is from the synthetic sample run. It is not a real funnel.

```text
Leads processed: 48
Accounts processed: 18
MQA accounts: 7

Stage distribution
  SAL: 5
  MQA: 22
  MQL: 5
  Raw: 16

Routing rules
  round_robin: 20
  nurture: 13
  named_account: 11
  fallback: 2
  data_quality_review: 2

SLA status
  breached: 21
  n/a: 16
  on_track: 8
  at_risk: 3
```

A named-account SAL keeps an explainable trail:

```text
L-007  Helios Freight  score 77.61  SAL
named-account override for ACC-002: Riley Okonkwo (Named enterprise account, East)
```

A personal-email lead can still match on company name, then route by territory:

```text
L-039  hannah.cole@gmail.com  Cobalt Ledger Inc
match_method=fuzzy_name  account=ACC-004
territory NA Mid-Market matched region/segment; pod na_midmarket
```

## Data Quality Guardrails

The pipeline checks required fields, flags duplicate emails, and keeps unknown values unknown.

Examples in the sample data:

- missing email or created_at goes to Data Quality Review
- a repeated email is marked as a duplicate of the first record
- blank industry or employee band stays blank and scores 0 fit points for that dimension
- incomplete records can still be scored, but the unknown fields remain visible

Missing evidence is not treated as negative evidence. It is treated as unknown.

## Repository Structure

```text
lead-scoring-routing-engine/
  README.md
  requirements.txt
  config/
    scoring.yaml
    routing.yaml
  data/
    sample_leads.csv
    sample_accounts.csv
    sample_activities.csv
  lead_engine/
  tests/
  .github/workflows/tests.yml
```

## Design Principles

- **Unknown stays unknown.** The engine does not fabricate firmographics or accounts.
- **Scores and routes must be explainable.** Sales should be able to see why a record moved.
- **Config over hard-coding.** Thresholds, territories, and capacities live in YAML.
- **Account context matters.** ABM qualification is an account decision, not only a person score.
- **Speed-to-lead is part of the system.** Routing without an SLA clock is incomplete.
- **Prototype first, platform second.** The same rules can later sit in Marketo, Salesforce, LeanData, and Demandbase.

The goal is not to claim a perfect scoring model. It is to show a reproducible revenue-engine pattern: score with evidence, match with discipline, route with an audit trail, and keep data quality visible.
