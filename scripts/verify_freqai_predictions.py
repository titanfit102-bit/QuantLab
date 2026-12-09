"""Verify inference evidence from every fresh FreqAI window inside the pinned image."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("predictions", type=Path)
    parser.add_argument("candles", type=Path)
    parser.add_argument("start")
    parser.add_argument("end_exclusive")
    parser.add_argument("horizon", type=int)
    parser.add_argument("prediction_days", type=int)
    args = parser.parse_args()
    paths = sorted(args.predictions.rglob("*_prediction.feather"))
    expected = pd.date_range(args.start, args.end_exclusive, freq="h", inclusive="left", tz="UTC")
    window_size = args.prediction_days * 24
    if len(paths) * window_size != len(expected):
        raise SystemExit("Incorrect number of model prediction windows")
    forecasts = pd.concat([pd.read_feather(path) for path in paths], ignore_index=True)
    dates = pd.to_datetime(forecasts["date"], utc=True)
    if not pd.DatetimeIndex(dates).equals(expected):
        raise SystemExit("Prediction timestamps do not match the registered period")
    valid = (forecasts["do_predict"] == 1) & np.isfinite(forecasts["&-return"])
    coverage_by_window = [float(valid.iloc[i:i + window_size].mean()) for i in range(0, len(valid), window_size)]
    if min(coverage_by_window) < 0.95:
        raise SystemExit("Insufficient valid predictions in a model window")

    rows = json.loads(args.candles.read_text())
    prices = pd.Series(
        [row[4] for row in rows], index=pd.to_datetime([row[0] for row in rows], unit="ms", utc=True)
    )
    actual = (prices.shift(-args.horizon) / prices - 1).reindex(expected).to_numpy()
    forecasts = forecasts["&-return"].to_numpy()
    mask = valid.to_numpy() & np.isfinite(actual)
    errors = abs(forecasts[mask] - actual[mask])
    print(json.dumps({
        "training_windows": len(paths),
        "prediction_rows": len(expected),
        "forecast_observations": int(mask.sum()),
        "coverage_by_window": coverage_by_window,
        "forecast_mae": float(errors.mean()),
        "zero_forecast_mae": float(abs(actual[mask]).mean()),
        "directional_accuracy": float((np.sign(forecasts[mask]) == np.sign(actual[mask])).mean()),
    }, allow_nan=False))
