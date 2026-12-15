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
COST = SPREAD_PER_SIDE + SLIPPAGE_PER_SIDE
MAX_EXPERIMENTS = 9
DAYS_MS = 24 * history.HOUR_MS
TRAIN = ("2021-08-01", "2023-01-01")
VALIDATION = ("2023-01-01", "2024-01-01")
PREVIOUSLY_EXPLORED = ("2026-07-01", "2026-10-01")
TEST_EDGES = ("2024-07-01", "2024-10-01", "2025-01-01", "2025-04-01", "2025-07-01",
              "2025-10-01", "2026-01-01", "2026-04-01", "2026-07-01", "2026-10-01")


def costs_per_side():
    return {"fee": FEE, "half_spread": SPREAD_PER_SIDE, "slippage": SLIPPAGE_PER_SIDE}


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

    def simulate(self, family, params, dates):
        start, stop = self.window(dates)
        balance, position = WALLET, 0.0
        equity, pnl = [], []
        first, final = self.rows[start], self.rows[stop - 1]
        require(first[5] > 0 and final[5] > 0
                and self.rows[start - 1][5] > 0 and self.rows[stop - 2][5] > 0,
                "Boundary candle is untradable or immediately follows a missing candle")
        passive_quantity = STAKE / (first[1] * (1 + COST) * (1 + FEE))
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
                proceeds = position * opening * (1 - COST) * (1 - FEE)
                pnl.append(proceeds - STAKE)
                balance += proceeds
                position = 0.0
            elif not position and enter and not last and balance >= STAKE:
                position = STAKE / (opening * (1 + COST) * (1 + FEE))
                balance -= STAKE
            equity.append(balance + position * close * (1 - COST) * (1 - FEE))
            passive_price = opening if last else close
            passive.append(WALLET - STAKE + passive_quantity * passive_price * (1 - COST) * (1 - FEE))
        result, daily = stats.metrics(equity, WALLET, pnl)
        matched, benchmark = stats.metrics(passive, WALLET)
        result["suppressed_gap_fills"] = suppressed_fills
        return result, daily, matched, benchmark, [self.regime(i) for i in range(start, stop, 24)]


def score(result, passive):
    return result["net_return"] - max(0.0, passive["net_return"]) - 0.25 * result["max_drawdown"]


def select(market, family, grid):
    trials = []
    for params in grid:
        result, _, passive, _, _ = market.simulate(family, params, TRAIN)
        trials.append({"parameters": params, "train_score": score(result, passive), "train": result})
    ordered = sorted(trials, key=lambda row: (-row["train_score"], row["parameters"]["lookback"],
                                             row["parameters"]["threshold_bps"]))[:3]
    for row in ordered:
        result, _, passive, _, _ = market.simulate(family, row["parameters"], VALIDATION)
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


def evaluate(plan, market):
    family = plan["family"]
    chosen, trials = select(market, family, plan["grid"])
    params = chosen["parameters"]
    _, valid_daily, _, valid_hold, valid_labels = market.simulate(family, params, VALIDATION)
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
    test_start, test_end = plan["test"]
    overlaps_prior_exploration = test_start < PREVIOUSLY_EXPLORED[1] and test_end > PREVIOUSLY_EXPLORED[0]
    return {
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
