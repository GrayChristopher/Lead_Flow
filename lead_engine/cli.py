"""CLI for sample-data generation and the scoring/routing pipeline."""

from __future__ import annotations

import argparse
from pathlib import Path

from lead_engine.pipeline import run_pipeline
from lead_engine.sample_data import generate_sample_data


ROOT = Path(__file__).resolve().parent.parent


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Score, match, and route B2B leads from config and CSV inputs."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    gen = sub.add_parser("generate", help="Regenerate synthetic sample CSVs with a fixed seed")
    gen.add_argument("--out", default=str(ROOT / "data"))
    gen.add_argument("--seed", type=int, default=42)

    run = sub.add_parser("run", help="Run the full pipeline on sample or custom CSVs")
    run.add_argument("--leads", default=str(ROOT / "data" / "sample_leads.csv"))
    run.add_argument("--accounts", default=str(ROOT / "data" / "sample_accounts.csv"))
    run.add_argument("--activities", default=str(ROOT / "data" / "sample_activities.csv"))
    run.add_argument("--scoring", default=str(ROOT / "config" / "scoring.yaml"))
    run.add_argument("--routing", default=str(ROOT / "config" / "routing.yaml"))
    run.add_argument("--out", default=str(ROOT / "output"))

    args = parser.parse_args(argv)
    if args.command == "generate":
        paths = generate_sample_data(args.out, seed=args.seed)
        print("Wrote synthetic sample data:")
        for path in paths:
            print(f"  {path}")
        return

    result = run_pipeline(
        leads_path=args.leads,
        accounts_path=args.accounts,
        activities_path=args.activities,
        scoring_path=args.scoring,
        routing_path=args.routing,
        output_dir=args.out,
    )
    print(result["summary"])
    print(f"Wrote outputs to {result['output_dir']}")
