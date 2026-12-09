"""Evaluate the frozen, forward-registered confirmation once its archive is published."""

import argparse
from datetime import date, datetime, timezone
import json
from pathlib import Path

from scripts import kraken_archive, research_suite, scientific_validation as evaluation
from scripts.verify_baseline import require

REGISTRATION = Path("research/QL-CONFIRMATION-001.json")


def ready(plan, today):
    start = date.fromisoformat(plan["start_date_utc"])
    end = date.fromisoformat(plan["end_date_exclusive_utc"])
    evidence = Path(plan["dataset_manifest"])
    return {
        "experiment_id": plan["experiment_id"],
        "state": "ready" if today >= end and evidence.is_file() else "awaiting_official_holdout",
        "start": str(start),
        "end_exclusive": str(end),
        "manifest_path": str(evidence),
        "strategy_sha256": plan["strategy_sha256"],
    }


def decision(plan, outcomes, comparisons):
    policy = plan["qualification"]
    strategy = plan["strategy"]
    base = outcomes[str(plan["selection_slippage_bps_per_side"])]
    risk = base[strategy]
    return {
        "minimum_trade_count": risk["trades"] >= policy["minimum_closed_trades"],
        "drawdown_limit": risk["max_drawdown"] <= policy["max_drawdown"],
        "beats_benchmarks_statistically": all(
            comparisons[name]["p_holm"] <= policy["holm_alpha"]
            and comparisons[name]["mean_daily_excess"] > 0
            for name in ("cash", "buy_hold")
        ),
        "beats_benchmarks_across_cost_scenarios": all(
            scores[strategy]["net_return"] > max(scores["cash"]["net_return"], scores["buy_hold"]["net_return"])
            for scores in outcomes.values()
        ),
    }


def execute(plan, workspace, cached_source=None):
    status = ready(plan, datetime.now(timezone.utc).date())
    require(status["state"] == "ready", "The future holdout archive has not been registered")
    source_hash = kraken_archive.sha256(Path(plan["strategy_file"]).read_bytes())
    require(source_hash == plan["strategy_sha256"], "Frozen strategy changed after registration")
    registration = {**plan, "strategies": {plan["strategy"]: plan["hypothesis"]}}
    dataset, source = research_suite.prepare(registration, workspace, cached_source=cached_source)
    require(dataset["quarter"] == plan["quarter"], "Wrong holdout quarter")
    end = evaluation.timestamp(plan["end_date_exclusive_utc"])
    start = evaluation.timestamp(plan["start_date_utc"])
    candles = research_suite.load(source / kraken_archive.CANDLES_FILE)
    rows = [row for row in candles if start <= row[0] < end]
    require(len(rows) * evaluation.MS_PER_HOUR == end - start, "Incomplete holdout coverage")
    results = workspace / "backtest"
    verified = research_suite.run_window(registration, dataset, source, results)
    _, trades = research_suite.read_export(results)
    costs, daily = evaluation.evaluate_window(rows, trades, registration, plan)
    strategy = plan["strategy"]
    comparisons = {}
    for reference in ("cash", "buy_hold"):
        differential = [model - benchmark for model, benchmark in zip(daily[strategy], daily[reference], strict=True)]
        comparisons[reference] = evaluation.bootstrap(
            differential, plan["bootstrap_block_days"], plan["bootstrap_repetitions"], plan["bootstrap_seed"]
        )
    evaluation.holm(comparisons)
    checks = decision(plan, costs, comparisons)
    return {
        "experiment_id": plan["experiment_id"],
        "classification": "confirmatory",
        "registration_sha256": kraken_archive.sha256(REGISTRATION.read_bytes()),
        "strategy_sha256": source_hash,
        "dataset_id": dataset["dataset_id"],
        "export_sha256": verified["export_sha256"],
        "outcomes": costs,
        "comparisons": comparisons,
        "checks": checks,
        "paper_candidates": [strategy] if all(checks.values()) else [],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, help="Run the confirmation after data is published")
    args = parser.parse_args()
    plan = research_suite.load(REGISTRATION)
    if args.workspace is None:
        report = ready(plan, datetime.now(timezone.utc).date())
    else:
        report = execute(plan, args.workspace)
        (args.workspace / "verified-confirmation.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(json.dumps(report, indent=2, allow_nan=False))
