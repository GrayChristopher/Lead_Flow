"""CLI for generation, scoring, backtest, simulation, and what-if comparison."""

from __future__ import annotations

import argparse
from pathlib import Path

from lead_engine.pipeline import run_pipeline
from lead_engine.sample_data import generate_sample_data
from lead_engine.whatif import run_whatif

ROOT = Path(__file__).resolve().parent.parent


def _add_io_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--leads", default=str(ROOT / "data" / "sample_leads.csv"))
    parser.add_argument("--accounts", default=str(ROOT / "data" / "sample_accounts.csv"))
    parser.add_argument("--activities", default=str(ROOT / "data" / "sample_activities.csv"))
    parser.add_argument("--scoring", default=str(ROOT / "config" / "scoring.yaml"))
    parser.add_argument("--routing", default=str(ROOT / "config" / "routing.yaml"))
    parser.add_argument("--out", default=str(ROOT / "output"))


def main(argv: list[str] | None = None) -> None:
    """Run the command-line interface."""
    parser = argparse.ArgumentParser(
        description="Score, match, route, backtest, and simulate B2B leads."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    gen = sub.add_parser("generate", help="Regenerate synthetic sample CSVs with a fixed seed")
    gen.add_argument("--out", default=str(ROOT / "data"))
    gen.add_argument("--seed", type=int, default=42)

    run = sub.add_parser("run", help="Run scoring, routing, backtest, simulation, and reports")
    _add_io_flags(run)

    whatif = sub.add_parser("whatif", help="Compare a candidate config before deploying it")
    _add_io_flags(whatif)
    whatif.add_argument("--candidate-scoring", default=str(ROOT / "config" / "scoring_whatif.yaml"))
    whatif.add_argument("--candidate-routing", default="")

    args = parser.parse_args(argv)
    if args.command == "generate":
        paths = generate_sample_data(args.out, seed=args.seed)
        print("Wrote synthetic sample data:")
        for path in paths:
            print(f"  {path}")
        return

    if args.command == "whatif":
        result = run_whatif(
            leads_path=args.leads,
            accounts_path=args.accounts,
            activities_path=args.activities,
            scoring_path=args.scoring,
            routing_path=args.routing,
            candidate_scoring=args.candidate_scoring or None,
            candidate_routing=args.candidate_routing or None,
            output_dir=args.out,
        )
        print(result["text"])
        print(f"Wrote what-if outputs to {args.out}")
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
