"""Chronological parameter selection and held-back historical diagnostics."""

import math
from statistics import mean

from scripts import kraken_history as history, scientific_validation as stats
from scripts.verify_baseline import require

FAMILIES = ("trend", "reversion", "breakout", "momentum")
REGIMES = ("bull", "bear", "sideways", "extreme")
WALLET = 1000
STAKE = 100
FEE = 0.004
SPREAD_PER_SIDE = 0.0005
SLIPPAGE_PER_SIDE = 0.0005
MAX_EXPERIMENTS = 9
BASE_SLIPPAGE_BPS = 5
STRESS_SLIPPAGE_BPS = 20
MIN_TEST_DAYS = 56
MIN_TEST_TRADES = 20
BLOCK_DAYS = 7
BOOTSTRAP_REPETITIONS = 2000
BOOTSTRAP_SEED = 521
ALPHA = 0.05
MULTIPLICITY = MAX_EXPERIMENTS * 2 * 2
DAYS_MS = 24 * history.HOUR_MS
TRAIN = ("2021-08-01", "2023-01-01")
VALIDATION = ("2023-01-01", "2024-01-01")
PREVIOUSLY_EXPLORED = ("2026-07-01", "2026-10-01")
TEST_EDGES = ("2024-07-01", "2024-10-01", "2025-01-01", "2025-04-01", "2025-07-01",
              "2025-10-01", "2026-01-01", "2026-04-01", "2026-07-01", "2026-10-01")


def costs_per_side():
    return {"fee": FEE, "half_spread": SPREAD_PER_SIDE, "slippage": SLIPPAGE_PER_SIDE}


def methodology():
    return {
        "version": 2,
        "wallet_eur": WALLET,
        "stake_eur": STAKE,
        "validation_finalists": 3,
        "hypothesis_source": "deterministic_validation_only",
        "slippage_bps_per_side": [BASE_SLIPPAGE_BPS, STRESS_SLIPPAGE_BPS],
        "minimum_test_days": MIN_TEST_DAYS,
        "minimum_closed_trades_per_scenario": MIN_TEST_TRADES,
        "bootstrap": {"method": "paired_circular_block_one_sided", "block_days": BLOCK_DAYS,
                      "repetitions": BOOTSTRAP_REPETITIONS, "seed": BOOTSTRAP_SEED},
        "multiplicity": {"method": "bonferroni", "comparisons": MULTIPLICITY, "alpha": ALPHA},
    }


def cumulative(values):
    totals = [0.0]
    for value in values:
        totals.append(totals[-1] + value)
    return totals


class Market:
    def __init__(self, rows):
        self.rows = rows
        self.first = rows[0][0]
        self.end = rows[-1][0] + history.HOUR_MS
        require(self.end <= history.timestamp("2026-10-01"), "Confirmation data is excluded")
        require(all(row[0] == self.first + i * history.HOUR_MS for i, row in enumerate(rows)),
                "Market input is not consecutive")
        self.closes = [row[4] for row in rows]
        self.highs = [row[2] for row in rows]
        self.lows = [row[3] for row in rows]
        self.sums = cumulative(self.closes)
        self.squares = cumulative(value**2 for value in self.closes)
        self.hourly_returns = [0.0] + [math.log(b / a) for a, b in zip(self.closes, self.closes[1:])]

    def window(self, dates):
        start, stop = map(history.timestamp, dates)
        require(self.first + 721 * history.HOUR_MS <= start < stop <= self.end, "Window outside warmed data")
        return (start - self.first) // history.HOUR_MS, (stop - self.first) // history.HOUR_MS

    def regime(self, first_hour):
        previous = first_hour - 1
        returns = self.hourly_returns[first_hour - 168:first_hour]
        average = mean(returns)
        annualized = math.sqrt(mean((value - average)**2 for value in returns) * 365 * 24)
        change = self.closes[previous] / self.closes[previous - 720] - 1
        if annualized >= 0.80:
            return "extreme"
        if change >= 0.08:
            return "bull"
        if change <= -0.08:
            return "bear"
        return "sideways"

    def signals(self, family, i, params):
        length = params["lookback"]
        threshold = params["threshold_bps"] / 10000
        # The observed close and all inputs precede execution at the next hourly open.
        close = self.closes[i]
        average = (self.sums[i] - self.sums[i-length]) / length
        if family == "trend":
            fast = max(4, length // 4)
            ratio = ((self.sums[i+1] - self.sums[i+1-fast]) / fast) / average - 1
            return ratio > threshold, ratio <= 0
        if family == "momentum":
            change = close / self.closes[i-length] - 1
            return change > threshold, change <= 0
        if family == "reversion":
            variance = max(0.0, (self.squares[i] - self.squares[i-length]) / length - average**2)
            band = math.sqrt(variance) * (threshold * 100)
            return band > 0 and close < average - band, close >= average
        high = max(self.highs[i-length:i])
        low = min(self.lows[i-length:i])
        return close > high * (1 + threshold), close < (high + low) / 2

    def through(self, end_exclusive):
        stop = (history.timestamp(end_exclusive) - self.first) // history.HOUR_MS
        require(0 < stop <= len(self.rows), "Calibration prefix is out of bounds")
        return Market(self.rows[:stop])

    def simulate(self, family, params, dates, *, slippage_bps=None):
        start, stop = self.window(dates)
        balance, position = WALLET, 0.0
        equity, pnl = [], []
        slippage = SLIPPAGE_PER_SIDE if slippage_bps is None else slippage_bps / 10000
        adverse = SPREAD_PER_SIDE + slippage
        entry_notionals, exit_notionals = [], []
        exposed_hours = 0
        first, final = self.rows[start], self.rows[stop - 1]
        require(first[5] > 0 and final[5] > 0
                and self.rows[start - 1][5] > 0 and self.rows[stop - 2][5] > 0,
                "Boundary candle is untradable or immediately follows a missing candle")
        passive_quantity = STAKE / (first[1] * (1 + adverse) * (1 + FEE))
        passive = []
        suppressed_fills = 0
        for index in range(start, stop):
            opening, close, volume = self.rows[index][1], self.closes[index], self.rows[index][5]
            last = index == stop - 1
            enter, exit_ = self.signals(family, index - 1, params)
            if volume <= 0 or self.rows[index - 1][5] <= 0:
                if ((position and exit_) or (not position and enter)) and not last:
                    suppressed_fills += 1
                enter, exit_ = False, False
            if position and (exit_ or last):
                proceeds = position * opening * (1 - adverse) * (1 - FEE)
                exit_notionals.append(position * opening)
                pnl.append(proceeds - STAKE)
                balance += proceeds
                position = 0.0
            elif not position and enter and not last and balance >= STAKE:
                position = STAKE / (opening * (1 + adverse) * (1 + FEE))
                entry_notionals.append(position * opening)
                balance -= STAKE
            exposed_hours += bool(position)
            equity.append(balance + position * close * (1 - adverse) * (1 - FEE))
            passive_price = opening if last else close
            passive.append(WALLET - STAKE + passive_quantity * passive_price * (1 - adverse) * (1 - FEE))
        result, daily = stats.metrics(equity, WALLET, pnl)
        matched, benchmark = stats.metrics(passive, WALLET)
        result["suppressed_gap_fills"] = suppressed_fills
        if slippage_bps is not None:
            result.update(execution_metrics(stop - start, exposed_hours,
                                            entry_notionals, exit_notionals, slippage))
            matched.update(execution_metrics(stop - start, stop - start - 1, [passive_quantity * first[1]],
                                             [passive_quantity * final[1]], slippage))
        return result, daily, matched, benchmark, [self.regime(i) for i in range(start, stop, 24)]


def execution_metrics(hours, exposed_hours, entries, exits, slippage):
    buy_notional, sell_notional = math.fsum(entries), math.fsum(exits)
    adverse = SPREAD_PER_SIDE + slippage
    fees = FEE * (buy_notional * (1 + adverse) + sell_notional * (1 - adverse))
    spread = (buy_notional + sell_notional) * SPREAD_PER_SIDE
    slippage_cost = (buy_notional + sell_notional) * slippage
    return {
        "exposure_fraction_of_hours": exposed_hours / hours,
        "trades": len(exits),
        "closed_trades_per_30_days": len(exits) * (30 * 24) / hours,
        "realized_costs_eur": {"fees": fees, "spread": spread, "slippage": slippage_cost,
                               "total": fees + spread + slippage_cost},
    }


def score(result, passive):
    return result["net_return"] - max(0.0, passive["net_return"]) - 0.25 * result["max_drawdown"]


def select(market, family, grid, *, isolated=False):
    train_market = market.through(TRAIN[1]) if isolated else market
    validation_market = market.through(VALIDATION[1]) if isolated else market
    trials = []
    for params in grid:
        result, _, passive, _, _ = train_market.simulate(family, params, TRAIN)
        trials.append({"parameters": params, "train_score": score(result, passive), "train": result})
    ordered = sorted(trials, key=lambda row: (-row["train_score"], row["parameters"]["lookback"],
                                             row["parameters"]["threshold_bps"]))[:3]
    for row in ordered:
        result, _, passive, _, _ = validation_market.simulate(family, row["parameters"], VALIDATION)
        row["validation_score"] = score(result, passive)
        row["validation"] = result
    return max(ordered, key=lambda row: row["validation_score"]), trials


def regime_summary(daily, passive, labels):
    return {
        label: {
            "days": len(values),
            "strategy_return_compounded": math.prod(1 + a for a, _ in values) - 1 if values else None,
            "buy_hold_return_compounded": math.prod(1 + b for _, b in values) - 1 if values else None,
            "mean_daily_excess_vs_buy_hold": mean(a - b for a, b in values) if values else None,
        }
        for label in REGIMES
        for values in [[(a, b) for a, b, current in zip(daily, passive, labels, strict=True) if current == label]]
    }


def compare_scenario(daily, hold_daily, trades):
    comparisons = {}
    for name, benchmark in (("cash", [0.0] * len(daily)), ("buy_hold", hold_daily)):
        paired = [value - ref for value, ref in zip(daily, benchmark, strict=True)]
        if len(paired) < MIN_TEST_DAYS or trades < MIN_TEST_TRADES:
            status = "insufficient_sample"
        elif min(paired) == max(paired):
            status = "constant_differences"
        else:
            status = "tested"
        comparison = {"status": status, "paired_days": len(paired),
                      "mean_daily_excess": mean(paired), "p_one_sided": None,
                      "p_adjusted_experiment_budget": None, "ci_95_unadjusted": None}
        if status == "tested":
            comparison.update(stats.bootstrap(paired, BLOCK_DAYS, BOOTSTRAP_REPETITIONS, BOOTSTRAP_SEED))
            comparison["p_adjusted_experiment_budget"] = min(1.0, comparison["p_one_sided"] * MULTIPLICITY)
        comparisons[name] = comparison
    return comparisons


def evaluate(plan, market):
    versioned = "methodology" in plan
    if versioned:
        require(plan["methodology"] == methodology() and plan["inference_budget"] == MULTIPLICITY,
                "Registered methodology differs from research engine")
        require(tuple(plan["train"]) == TRAIN and tuple(plan["validation"]) == VALIDATION
                and VALIDATION[1] <= plan["test"][0] < plan["test"][1],
                "Research windows overlap or differ from the calibration design")
    family = plan["family"]
    chosen, trials = select(market, family, plan["grid"], isolated=versioned)
    params = chosen["parameters"]
    validation_market = market.through(VALIDATION[1]) if versioned else market
    _, valid_daily, _, valid_hold, valid_labels = validation_market.simulate(family, params, VALIDATION)
    test_start, test_end = plan["test"]
    overlaps_prior_exploration = test_start < PREVIOUSLY_EXPLORED[1] and test_end > PREVIOUSLY_EXPLORED[0]
    extras = {}
    if versioned:
        test_market = market.through(test_end)
        metrics, daily, hold, hold_daily, labels = test_market.simulate(
            family, params, plan["test"], slippage_bps=BASE_SLIPPAGE_BPS)
        stress, stress_daily, stress_hold, stress_hold_daily, _ = test_market.simulate(
            family, params, plan["test"], slippage_bps=STRESS_SLIPPAGE_BPS)
        comparisons = compare_scenario(daily, hold_daily, metrics["trades"])
        stress_comparisons = compare_scenario(stress_daily, stress_hold_daily, stress["trades"])
        positive = not overlaps_prior_exploration and all(
            item["status"] == "tested" and item["mean_daily_excess"] > 0
            and item["p_adjusted_experiment_budget"] <= ALPHA
            for item in (*comparisons.values(), *stress_comparisons.values())
        )
        extras = {"methodology": plan["methodology"], "costs_per_side": costs_per_side(),
                  "stress": {"costs_per_side": {**costs_per_side(), "slippage": STRESS_SLIPPAGE_BPS / 10000},
                             "parameters": params, "strategy": stress, "buy_hold": stress_hold,
                             "comparisons": stress_comparisons}}
    else:
        metrics, daily, hold, hold_daily, labels = market.simulate(family, params, plan["test"])
        comparisons = {}
        for name, benchmark in (("cash", [0.0] * len(daily)), ("buy_hold", hold_daily)):
            paired = [value - ref for value, ref in zip(daily, benchmark, strict=True)]
            result = stats.bootstrap(paired, 7, 2000, 521)
            result["p_adjusted_experiment_budget"] = min(1.0, result["p_one_sided"] * 2 * MAX_EXPERIMENTS)
            comparisons[name] = result
        positive = all(
            item["mean_daily_excess"] > 0 and item["p_adjusted_experiment_budget"] <= 0.05
            for item in comparisons.values()
        ) and metrics["trades"] >= 20
    return {
        **extras,
        "classification": "retrospective",
        "overlaps_prior_exploration": overlaps_prior_exploration,
        "hypothesis_supported_in_historical_window": positive,
        "decision": "historical_signal_only" if positive else "insufficient_or_negative",
        "validation_choice": chosen,
        "parameter_trials": trials,
        "validation_regimes": regime_summary(valid_daily, valid_hold, valid_labels),
        "test_metrics": metrics,
        "cash_return": 0.0,
        "buy_hold": hold,
        "test_regimes": regime_summary(daily, hold_daily, labels),
        "test_comparisons": comparisons,
        "paper_candidates": [],
    }
