"""Run and verify a preregistered exploratory suite with a pinned Freqtrade image."""

import argparse
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
import subprocess
from zipfile import ZipFile

from scripts import kraken_archive
from scripts.verify_baseline import require

IMAGE = "freqtradeorg/freqtrade@sha256:0cc4b6dc9b16e0516d27efae1765e925da7d6aea5c8f3c3825930ffe3098d7c7"
CONFIG = Path("user_data/config.json")


def load(path):
    return json.loads(path.read_text())


def read_export(results):
    archives = list(results.glob("backtest-result-*.zip"))
    require(len(archives) == 1, "Expected one new Freqtrade ZIP")
    archive, = archives
    with ZipFile(archive) as result:
        summaries = json.loads(result.read(archive.stem + ".json"))["strategy"]
    return archive, summaries


def window_bounds(experiment):
    start = datetime.fromisoformat(experiment["start_date_utc"]).replace(tzinfo=timezone.utc)
    end_exclusive = datetime.fromisoformat(experiment["end_date_exclusive_utc"]).replace(tzinfo=timezone.utc)
    return start, end_exclusive - timedelta(hours=1)


def verify(results, experiment, dataset):
    archive, summaries = read_export(results)
    require(summaries.keys() == experiment["strategies"].keys(), "Unexpected strategy set")

    start, last = window_bounds(experiment)
    first_ms, last_ms = (int(moment.timestamp() * 1000) for moment in (start, last))
    report = {}
    for name, stats in summaries.items():
        require(stats["backtest_start_ts"] == first_ms and stats["backtest_end_ts"] == last_ms,
                f"{name}: coverage differs from preregistration")
        require(stats["starting_balance"] == experiment["wallet_eur"]
                and stats["stake_amount"] == experiment["stake_eur"], f"{name}: capital mismatch")
        trades = stats["trades"]
        require(stats["total_trades"] == len(trades), f"{name}: trade count mismatch")
        for trade in trades:
            require(trade["pair"] == experiment["pair"] and trade["is_short"] is False,
                    f"{name}: invalid trade market or direction")
            require(trade["fee_open"] == trade["fee_close"] == experiment["fee_per_side"],
                    f"{name}: invalid trade fee")
            require(first_ms <= trade["open_timestamp"] <= trade["close_timestamp"] <= last_ms,
                    f"{name}: trade outside registered window")
        pnl = math.fsum(trade["profit_abs"] for trade in trades)
        require(math.isclose(pnl, stats["profit_total_abs"], rel_tol=1e-8, abs_tol=1e-8),
                f"{name}: P&L differs from trade export")
        report[name] = {
            "trades": len(trades),
            "pnl_eur": pnl,
            "net_return": stats["profit_total"],
            "max_account_drawdown": stats["max_drawdown_account"],
            "profit_factor": stats["profit_factor"] if stats["losses"] else None,
            "expectancy_eur": pnl / len(trades) if trades else None,
            "win_rate": stats["wins"] / len(trades) if trades else None,
        }
    return {
        "experiment_id": experiment["experiment_id"],
        "classification": experiment["classification"],
        "dataset_id": dataset["dataset_id"],
        "ohlcv_sha256": dataset["ohlcv_sha256"],
        "config_sha256": kraken_archive.sha256(CONFIG.read_bytes()),
        "export_sha256": kraken_archive.sha256(archive.read_bytes()),
        "pair": experiment["pair"],
        "start_utc": start.isoformat(),
        "last_candle_utc": last.isoformat(),
        "fee_per_side": experiment["fee_per_side"],
        "strategies": report,
    }


def prepare(experiment, workspace, cached_source=None):
    expected_data = load(Path(experiment["dataset_manifest"]))
    config = load(CONFIG)
    require(config["dry_run"] is True and config["trading_mode"] == "spot"
            and config["exchange"]["name"] == "kraken"
            and config["exchange"]["pair_whitelist"] == [experiment["pair"]]
            and not config["exchange"].get("key") and not config["exchange"].get("secret")
            and not config.get("api_server", {}).get("enabled")
            and not config.get("telegram", {}).get("enabled")
            and config["fee"] == experiment["fee_per_side"], "Invalid research config")
    workspace.mkdir(parents=True, exist_ok=True)
    data = cached_source or kraken_archive.build(expected_data["quarter"], workspace / "data")
    require(load(data / "manifest.json") == expected_data, "Dataset version differs from registration")
    require(kraken_archive.sha256((data / kraken_archive.CANDLES_FILE).read_bytes())
            == expected_data["ohlcv_sha256"], "Historical candles differ from the pinned manifest")
    return expected_data, data


def run_window(experiment, dataset, data, results, log=None):
    results.mkdir(parents=True)
    results.chmod(0o777)
    start, last = window_bounds(experiment)
    timerange = f"{start:%Y%m%dT%H%M}-{last:%Y%m%dT%H%M}"
    subprocess.run(
        [
            "docker", "run", "--rm", "--cap-drop=ALL", "--security-opt=no-new-privileges",
            "-v", f"{CONFIG.parent.resolve()}:/inputs:ro",
            "-v", f"{data.resolve()}:/data:ro",
            "-v", f"{results.resolve()}:/results", IMAGE,
            "backtesting", "--config", "/inputs/config.json", "--strategy-path", "/inputs/strategies",
            "--datadir", "/data", "--timerange", timerange,
            "--fee", str(experiment["fee_per_side"]), "--data-format-ohlcv", "json",
            "--cache", "none", "--export", "trades", "--backtest-directory", "/results",
            "--strategy-list", *experiment["strategies"],
        ],
        check=True,
        timeout=360,
        stdout=log,
        stderr=subprocess.STDOUT if log is not None else None,
    )
    report = verify(results, experiment, dataset)
    text = json.dumps(report, indent=2, allow_nan=False) + "\n"
    (results / "verified-research.json").write_text(text)
    return report


def run(registration, workspace):
    experiment = load(registration)
    expected_data, data = prepare(experiment, workspace)
    report = run_window(experiment, expected_data, data, workspace / "results")
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("registration", type=Path)
    parser.add_argument("--workspace", type=Path, required=True, help="Workspace with no prior results")
    options = parser.parse_args()
    run(options.registration, options.workspace)
