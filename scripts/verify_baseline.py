"""Verify the Freqtrade export for QuantLab's registered engineering baseline."""

import argparse
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
from zipfile import ZipFile

EXPECTED_DATA_SHA256 = "ed53981fe8a0a9053f018f1362c92480192d40d187fa7ae519bf58b9fcc95c3f"
FEE = 0.004
UTC = dt.timezone.utc


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify(results_dir, dataset_manifest):
    dataset = json.loads(dataset_manifest.read_text())
    require(dataset["sha256"] == EXPECTED_DATA_SHA256, "Fixed dataset hash changed")
    archives = list(results_dir.glob("backtest-result-*.zip"))
    require(len(archives) == 1, "Expected exactly one Freqtrade result archive")
    archive, = archives
    with ZipFile(archive) as result:
        report = json.loads(result.read(archive.stem + ".json"))
    stats = report["strategy"]["PublicBaseline"]
    start = int(dt.datetime(2026, 11, 20, tzinfo=UTC).timestamp() * 1000)
    end = int(dt.datetime(2026, 12, 6, 23, tzinfo=UTC).timestamp() * 1000)
    require(stats["backtest_start_ts"] == start, "Unexpected backtest start")
    require(stats["backtest_end_ts"] == end, "Unexpected final candle")
    require(stats["starting_balance"] == 1000, "Unexpected virtual starting balance")
    require(stats["stake_amount"] == 100, "Unexpected virtual stake")
    trades = stats["trades"]
    require(len(trades) == stats["total_trades"], "Trade count inconsistent")
    for trade in trades:
        require(trade["pair"] == "BTC/EUR" and trade["is_short"] is False, "Unexpected trade market")
        require(trade["fee_open"] == FEE and trade["fee_close"] == FEE, "Incorrect simulated fees")
        require(start <= trade["open_timestamp"] <= trade["close_timestamp"] <= end,
                "Trade outside the registered period")

    metrics = {key: stats[key] for key in (
        "total_trades", "profit_total", "profit_total_abs", "max_drawdown_account", "wins", "losses",
        "draws", "profit_factor", "starting_balance", "final_balance", "stake_amount",
    )}
    require(all(math.isfinite(value) for value in metrics.values()), "Non-finite result")
    require(math.isclose(sum(row["profit_abs"] for row in trades), stats["profit_total_abs"],
                         rel_tol=1e-8, abs_tol=1e-8), "Trade P&L differs from reported P&L")
    return {
        "strategy": "PublicBaseline",
        "pair": "BTC/EUR",
        "first_candle_utc": dt.datetime.fromtimestamp(start / 1000, UTC).isoformat(),
        "last_candle_utc": dt.datetime.fromtimestamp(end / 1000, UTC).isoformat(),
        "fee_per_side": FEE,
        "fee_verified_on_exported_trades": bool(trades),
        "dataset": dataset,
        "result_zip_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
        "metrics": metrics,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results_dir", type=Path)
    parser.add_argument("dataset_manifest", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.results_dir, args.dataset_manifest), indent=2, allow_nan=False))
