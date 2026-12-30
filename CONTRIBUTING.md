# Contributing

This repository is LeadFlow, a portfolio demonstration of a B2B lead scoring and routing engine. Changes should keep the operating model inspectable.

## Setup

```bash
pip install -r requirements.txt
python -m lead_engine generate
python -m lead_engine run
python -m pytest --cov=lead_engine --cov-report=term-missing
python -m ruff check .
```

## Guidelines

- Keep scoring, matching, and routing deterministic.
- Leave unknown values unknown. Do not infer firmographics.
- Keep sample data labeled synthetic.
- Add or update tests for scoring, matching, routing, and data-quality behavior.
- Do not commit credentials or live CRM payloads.
- Run lint and tests before opening a pull request.

## Pull requests

Describe the operating change, the config files affected, and the synthetic before/after stage or routing counts when a threshold or territory rule changes.
