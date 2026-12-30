# Production Mapping

This prototype is a design model for a production revenue engine. It does not call Marketo, Salesforce, HubSpot, LeanData, Demandbase, or 6sense.

All sample records, scores, conversion rates, and SLA figures in this repository are synthetic.

## Concept map

| Engine concept | Marketo | Salesforce | HubSpot | LeanData | Demandbase / 6sense |
| --- | --- | --- | --- | --- | --- |
| Fit score | Demographic score or person score campaign | `Lead.Fit_Score__c` / `Contact.Fit_Score__c` | Contact score / predictive score | Used as a routing filter | Account fit / ICP tier |
| Engagement score | Behavior score, interesting moments, score decay campaigns | `Lead.Engagement_Score__c` | Contact engagement properties | Recency filters before assignment | Engagement minutes, account engagement |
| Negative score | Unsubscribe, invalid, competitor, and student campaigns | `Lead.HasOptedOutOfEmail`, bounce flags | Unsubscribed / bounced contact flags | Exclusion nodes | Suppression lists |
| MQL threshold | Smart campaign: score >= threshold and fit floor | Lead Status = MQL | Lifecycle stage = MQL | Route only MQL+ | Not the ABM qualifier by itself |
| Lead-to-account match | Marketo lead-account association or SFDC sync | Lead convert / Account lookup | Company association | Matching graph: domain, then fuzzy name | Account identification |
| MQA rollup | Account-level smart list or ABM program | `Account.Account_Score__c`, `Account.ABM_Stage__c` | Company score / target account | Route by matched account | Account score, buying stage, intent surge |
| Named account | N/A or CRM owner sync | Account owner / named account flag | Company owner | Explicit owner node | Target account list owner |
| Territory + round robin | Limited; usually CRM-side | Assignment rules and queues | Workflows and rotating owners | Round robin, territory, capacity | Usually downstream of CRM |
| SLA timer | Alerting only | Task / first-touch SLA fields | Task due dates / SLA workflows | SLA and hold-until nodes | Speed-to-lead reporting |
| Audit trail | Activity log and campaign membership | `Lead.Routing_Audit__c` | Contact timeline | Routing history | Account journey history |

## Example Marketo programs

These names are illustrative field and program labels, not a live instance export.

- `Scoring.Fit.Industry`
- `Scoring.Fit.Employee Band`
- `Scoring.Behavior.Demo Request`
- `Scoring.Decay.Nightly`
- `Scoring.Negative.Competitor`
- `Lifecycle.MQL Threshold`
- `Lifecycle.Recycle to Nurture`
- `ABM.MQA Qualification`

Suggested Marketo fields:

- `leadScore`
- `demographicScore`
- `behaviorScore`
- `leadStatus`
- `MQLflag`
- `unsubscribed`

Decay belongs in a nightly campaign, not in a one-time form fill score. A demo request from last quarter should not keep the same weight as a demo request from yesterday.

## Example Salesforce fields

Lead / Contact:

- `Lead_Score__c`
- `Fit_Score__c`
- `Engagement_Score__c`
- `Negative_Score__c`
- `Status`
- `SLA_Status__c`
- `Routing_Audit__c`
- `Matched_Account__c`

Account:

- `Account_Score__c`
- `ABM_Stage__c`
- `Intent_Surge__c`
- `Intent_As_Of__c`
- `OwnerId`
- `Named_Account__c`

Assignment rules can cover simple territory routing. LeanData is the better home for matching, named accounts, round robin, capacity, working hours, and SLA re-route.

## Example LeanData flow

```text
New Lead
  -> Data quality check
  -> Match to account (domain, then fuzzy name)
  -> If duplicate or missing required fields: Data Quality Review
  -> If Raw and no account owner: Nurture
  -> If named account: named owner
  -> Else if matched account has owner: account owner
  -> Else territory by region, then segment
  -> Round robin in pod with capacity and availability
  -> If SLA breached: re-route to next eligible owner
  -> Else fallback queue
```

## Intent mapping

Demandbase or 6sense intent should land on the account, not be guessed onto the lead.

- Surge present and timestamped: add decayed account intent points
- Surge unknown: leave unknown, do not treat as "no intent"
- Buying stage can inform MQA review, but this prototype uses a transparent account score

## Field mapping file

See `config/field_mapping.yaml`.

The pipeline writes mock payloads to `output/mock_crm_payloads.json`. Those payloads are for review only. No API call is made.

## Change management

Before changing a threshold in Marketo or a LeanData node:

1. Run the current config
2. Run `python -m lead_engine whatif`
3. Review stage deltas, routing deltas, and owner load
4. Only then deploy the production change

That is the operating habit this repo is meant to demonstrate.
