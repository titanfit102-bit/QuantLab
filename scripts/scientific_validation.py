"""Chronological diagnostics for a registered, previously explored dataset."""

import argparse
from datetime import date, timedelta
import json
import math
from pathlib import Path
import random
from statistics import mean, stdev
import subprocess

from scripts import kraken_archive, research_suite
from scripts.verify_baseline import require

MS_PER_HOUR = 3_600_000
MS_PER_DAY = 24 * MS_PER_HOUR


def windows(plan, registration):
    first = date.fromisoformat(plan["first_training_date_utc"])
    limits = [plan["train_days"], plan["validation_days"], plan["test_days"], plan["folds"]]
    require(all(type(value) is int and value > 0 for value in limits), "Invalid fold lengths")
    require(plan["folds"] <= 4, "Too many folds for the bounded runner")
    train, validate, test, count = limits
    layouts = []
    for offset in range(count):
        start = first + timedelta(days=offset * test)
        edges = [start + timedelta(days=days) for days in (0, train, train + validate, train + validate + test)]
        require(str(edges[0]) >= registration["start_date_utc"]
                and str(edges[-1]) <= registration["end_date_exclusive_utc"],
                "Fold outside registered exploratory coverage")
        layouts.append(list(zip(map(str, edges[:-1]), map(str, edges[1:]), strict=True)))
    return layouts


def additional_cost(trade, rate, fee):
    entry = trade["open_rate"] * (1 + fee)
    exit_ = trade["close_rate"] * (1 - fee)
    return trade["amount"] * rate * (entry + exit_)


def strategy_equity(rows, trades, wallet, fee, adverse):
    trades = sorted(trades, key=lambda trade: (trade["open_timestamp"], trade["close_timestamp"]))
    require(all(a["close_timestamp"] <= b["open_timestamp"] for a, b in zip(trades, trades[1:])),
            "Overlapping trades in a single-position backtest")
    realized = wallet
    index = 0
    equity = []
    pnl = [trade["profit_abs"] - additional_cost(trade, adverse, fee) for trade in trades]
    for stamp, _, _, _, price, _ in rows:
        while index < len(trades) and trades[index]["close_timestamp"] <= stamp:
            realized += pnl[index]
            index += 1
        value = realized
        if index < len(trades) and trades[index]["open_timestamp"] <= stamp:
            trade = trades[index]
            exit_value = price * (1 - fee) * (1 - adverse)
            entry_value = trade["open_rate"] * (1 + fee) * (1 + adverse)
            value += trade["amount"] * (exit_value - entry_value)
        equity.append(value)
    require(index == len(trades), "Trade exit lies after the final valuation")
    return equity, pnl


def buy_and_hold(rows, wallet, stake, fee, adverse):
    entry = rows[0][1] * (1 + adverse) * (1 + fee)
    quantity = stake / entry
    proceeds_rate = quantity * (1 - adverse) * (1 - fee)
    equity = [wallet - stake + proceeds_rate * row[4] for row in rows]
    # Freqtrade force-exits at the open of the final candle.
    equity[-1] = wallet - stake + proceeds_rate * rows[-1][1]
    return equity


def metrics(hourly, wallet, pnl=None):
    require(len(hourly) % 24 == 0 and all(value > 0 and math.isfinite(value) for value in hourly),
            "Invalid equity observations")
    day_ends = [wallet, *hourly[23::24]]
    daily = [b / a - 1 for a, b in zip(day_ends, day_ends[1:])]
    peak = wallet
    drawdown = 0
    for value in hourly:
        peak = max(peak, value)
        drawdown = max(drawdown, 1 - value / peak)
    average = mean(daily)
    deviation = stdev(daily) if len(daily) > 1 else 0
    downside = math.sqrt(mean(min(0, value) ** 2 for value in daily))
    result = {
        "net_return": hourly[-1] / wallet - 1,
        "max_drawdown": drawdown,
        "sharpe_daily_annualized": average / deviation * math.sqrt(365) if deviation else None,
        "sortino_daily_annualized": average / downside * math.sqrt(365) if downside else None,
    }
    if pnl is not None:
        wins = [value for value in pnl if value > 0]
        losses = [value for value in pnl if value < 0]
        result.update(
            trades=len(pnl),
            win_rate=len(wins) / len(pnl) if pnl else None,
            expectancy_eur=mean(pnl) if pnl else None,
            profit_factor=math.fsum(wins) / -math.fsum(losses) if losses else None,
        )
    return result, daily


def bootstrap(differences, block, repetitions, seed):
    n = len(differences)
    require(0 < block <= n // 4 and 1000 <= repetitions <= 10000, "Invalid bootstrap design")
    observed = mean(differences)
    rng = random.Random(seed)
    simulations = []
    for _ in range(repetitions):
        values = []
        while len(values) < n:
            start = rng.randrange(n)
            values.extend(differences[(start + offset) % n] for offset in range(block))
        simulations.append(mean(values[:n]))
    simulations.sort()
    return {
        "mean_daily_excess": observed,
        "ci_95_unadjusted": [simulations[int(0.025 * repetitions)], simulations[int(0.975 * repetitions)]],
        "p_one_sided": (1 + sum(value - observed >= observed for value in simulations)) / (repetitions + 1),
    }


def holm(comparisons):
    sorted_results = sorted(comparisons.values(), key=lambda result: result["p_one_sided"])
    adjusted = 0
    for index, result in enumerate(sorted_results):
        adjusted = max(adjusted, min(1.0, (len(sorted_results) - index) * result["p_one_sided"]))
        result["p_holm"] = adjusted


def rank(scores):
    return sorted(scores, key=lambda name: (-scores[name]["net_return"], name))


def evaluate_window(rows, stats, registration, plan):
    wallet = registration["wallet_eur"]
    stake = registration["stake_eur"]
    fee = registration["fee_per_side"]
    daily = {}
    reports = {}
    for slippage in plan["slippage_bps_per_side"]:
        adverse = (plan["spread_bps_round_trip"] / 2 + slippage) / 10000
        label = str(slippage)
        buy_hold = buy_and_hold(rows, wallet, stake, fee, adverse)
        scores = {
            "cash": metrics([wallet] * len(rows), wallet),
            "buy_hold": metrics(buy_hold, wallet),
        }
        for name, result in stats.items():
            equity, pnl = strategy_equity(rows, result["trades"], wallet, fee, adverse)
            scores[name] = metrics(equity, wallet, pnl)
        reports[label] = {name: result for name, (result, _) in scores.items()}
        if slippage == plan["selection_slippage_bps_per_side"]:
            daily = {name: series for name, (_, series) in scores.items()}
    require(bool(daily), "Missing registered selection cost scenario")
    return reports, daily


def timestamp(day):
    return (date.fromisoformat(day) - date(1970, 1, 1)).days * MS_PER_DAY


def run_validation(plan_path, work):
    plan = research_suite.load(plan_path)
    exploratory = research_suite.load(Path(plan["exploratory_registration"]))
    require(plan["classification"] == "retrospective", "This dataset was previously explored")
    folds = windows(plan, exploratory)
    require(all(0 <= cost <= 100 for cost in plan["slippage_bps_per_side"])
            and 0 <= plan["spread_bps_round_trip"] <= 200, "Invalid transaction cost scenario")
    dataset, source = research_suite.prepare(exploratory, work)
    candles = research_suite.load(source / kraken_archive.CANDLES_FILE)
    output = subprocess.check_output(
        [
            "docker", "run", "--rm", "--network=none", "--cap-drop=ALL",
            "--security-opt=no-new-privileges", "--entrypoint", "python", "-e", "PYTHONPATH=/freqtrade",
            "-v", f"{Path('scripts/check_lookahead.py').resolve()}:/checks/check.py:ro",
            "-v", f"{Path('user_data/strategies').resolve()}:/strategies:ro",
            "-v", f"{source.resolve()}:/data:ro", research_suite.IMAGE, "/checks/check.py",
            f"/data/{kraken_archive.CANDLES_FILE}", "/strategies", *exploratory["strategies"],
        ],
        text=True,
        timeout=180,
    )
    print(output, end="")
    names = list(exploratory["strategies"])
    daily_oos = {name: [] for name in [*names, "cash", "buy_hold"]}
    chosen_daily = []
    all_windows = {}
    fold_results = []
    base = str(plan["selection_slippage_bps_per_side"])
    for fold_number, fold in enumerate(folds, 1):
        for start, end in fold:
            if (start, end) in all_windows:
                continue
            registration = {**exploratory, "start_date_utc": start, "end_date_exclusive_utc": end}
            results = work / f"{start}_{end}"
            log_path = results.with_suffix(".log")
            print(f"Running chronological window {start} through {end} (exclusive)", flush=True)
            with log_path.open("w") as log:
                try:
                    summary = research_suite.run_window(registration, dataset, source, results, log=log)
                except (ValueError, KeyError, subprocess.SubprocessError):
                    print("\n".join(log_path.read_text().splitlines()[-40:]))
                    raise
            _, stats = research_suite.read_export(results)
            rows = [row for row in candles if timestamp(start) <= row[0] < timestamp(end)]
            require(len(rows) * MS_PER_HOUR == timestamp(end) - timestamp(start), "Missing window candles")
            reports, daily = evaluate_window(rows, stats, exploratory, plan)
            all_windows[start, end] = reports, daily, summary["export_sha256"]

        train, validation, test = [all_windows[window][0][base] for window in fold]
        shortlist = rank({name: train[name] for name in names})[:3]
        chosen = rank({name: validation[name] for name in shortlist})[0]
        test_costs, test_daily, _ = all_windows[fold[2]]
        for name, returns in test_daily.items():
            daily_oos[name].extend(returns)
        chosen_daily.extend(test_daily[chosen])
        fold_results.append({
            "fold": fold_number,
            "train": fold[0],
            "validation": fold[1],
            "test": fold[2],
            "selected": chosen,
            "training_shortlist": shortlist,
            "train_net_return": train[chosen]["net_return"],
            "validation_net_return": validation[chosen]["net_return"],
            "test_net_return": test[chosen]["net_return"],
            "test_minus_validation_net_return": test[chosen]["net_return"] - validation[chosen]["net_return"],
            "test_cost_scenarios": test_costs,
        })
    comparisons = {}
    for name in names:
        for reference in ("cash", "buy_hold"):
            differences = [a - b for a, b in zip(daily_oos[name], daily_oos[reference], strict=True)]
            comparisons[f"{name}_vs_{reference}"] = bootstrap(
                differences, plan["bootstrap_block_days"], plan["bootstrap_repetitions"], plan["bootstrap_seed"]
            )
    holm(comparisons)
    compounded_return = {name: math.prod(1 + r for r in returns) - 1 for name, returns in daily_oos.items()}
    return {
        "experiment_id": plan["experiment_id"],
        "classification": plan["classification"],
        "dataset_id": dataset["dataset_id"],
        "prefix_checks": output.splitlines(),
        "unique_window_exports": {"/".join(window): record[2] for window, record in all_windows.items()},
        "nonoverlapping_test_days": len(chosen_daily),
        "walk_forward_selected_return": math.prod(1 + value for value in chosen_daily) - 1,
        "fixed_rule_and_benchmark_test_returns": compounded_return,
        "folds": fold_results,
        "paired_daily_bootstrap": comparisons,
        "paper_candidates": [],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--workspace", type=Path, required=True)
    args = parser.parse_args()
    result = run_validation(args.plan, args.workspace)
    report = json.dumps(result, indent=2, allow_nan=False) + "\n"
    (args.workspace / "verified-validation.json").write_text(report)
    # Keep the durable CI log evidence compact while retaining every metric in the artifact.
    compact = {key: value for key, value in result.items() if key != "folds"}
    compact["folds"] = [
        {key: value for key, value in fold.items() if key != "test_cost_scenarios"}
        for fold in result["folds"]
    ]
    print(json.dumps(compact, indent=2, allow_nan=False))
