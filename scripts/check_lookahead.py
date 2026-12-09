"""Check point-in-time consistency of actual Freqtrade strategy signals on market data."""

import argparse
import importlib
import json
from pathlib import Path
import sys

import pandas as pd
from pandas.testing import assert_frame_equal


def signals(strategy_class, candles):
    strategy = strategy_class({})
    metadata = {"pair": "BTC/EUR"}
    indicators = strategy.populate_indicators(candles.copy(), metadata)
    entered = strategy.populate_entry_trend(indicators, metadata)
    exited = strategy.populate_exit_trend(entered, metadata)
    signal_columns = exited.reindex(columns=["enter_long", "exit_long"]).fillna(0).astype("int8")
    fields = exited.drop(columns=["enter_long", "exit_long"], errors="ignore")
    return pd.concat([fields, signal_columns], axis=1)


def check(strategy_class, candles):
    full = signals(strategy_class, candles)
    sample_points = set(range(strategy_class.startup_candle_count + 1, len(candles), 24))
    for label in ("enter_long", "exit_long"):
        sample_points.update(index + 1 for index in full.index[full[label] == 1])
    for stop in sorted(sample_points):
        prefix = signals(strategy_class, candles.iloc[:stop])
        assert_frame_equal(full.iloc[:stop], prefix, check_exact=False, rtol=1e-10, atol=1e-10)
    return len(sample_points)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("strategy_dir")
    parser.add_argument("strategies", nargs="+")
    args = parser.parse_args()
    sys.path.insert(0, args.strategy_dir)
    public = importlib.import_module("PublicBaseline")
    baselines = importlib.import_module("ResearchBaselines")
    candles = pd.DataFrame(
        json.loads(args.data.read_text()), columns=["date", "open", "high", "low", "close", "volume"]
    )
    candles["date"] = pd.to_datetime(candles["date"], unit="ms", utc=True)
    for name in args.strategies:
        module = public if name == "PublicBaseline" else baselines
        print(f"{name}: {check(getattr(module, name), candles)} prefix comparisons passed")
