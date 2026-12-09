"""Run CPU-only FreqAI benchmarks against matched classical Freqtrade rules."""

import argparse
from datetime import timedelta
import json
from pathlib import Path
import subprocess

from scripts import kraken_archive, research_suite
from scripts.verify_baseline import require

IMAGE = "freqtradeorg/freqtrade@sha256:8ab9efee447bedb5b9e31eeaaca0b11252168d6d86c57404c3494d5b43f5538c"
STRATEGY = "FreqAIBaseline"


def model_config(plan, model, parameters):
    return {
        "enabled": True,
        # This backtest supplies verified local archive candles instead of the Kraken API.
        "override_exchange_checks": True,
        "identifier": model,
        "train_period_days": plan["training_days"],
        "backtest_period_days": plan["prediction_days"],
        "save_backtest_models": False,
        "activate_tensorboard": False,
        "data_kitchen_thread_count": 1,
        "feature_parameters": {
            "include_timeframes": ["1h"],
            "include_corr_pairlist": [],
            "include_shifted_candles": 0,
            "indicator_periods_candles": [48],
            "label_period_candles": plan["label_horizon_candles"],
        },
        "data_split_parameters": {"test_size": 0, "shuffle": False},
        "model_training_parameters": parameters,
        "quantlab_entry_forecast_threshold": plan["entry_forecast_threshold"],
        "quantlab_exit_forecast_threshold": plan["exit_forecast_threshold"],
    }


def run_model(model, parameters, plan, registration, data, dataset, workspace):
    workspace.mkdir()
    state = workspace / "state"
    state.mkdir()
    state.chmod(0o777)
    results = workspace / "results"
    results.mkdir()
    results.chmod(0o777)
    config = workspace / "freqai.json"
    config.write_text(json.dumps({"freqai": model_config(plan, model, parameters)}))
    since, last = research_suite.window_bounds(registration)
    end_exclusive = last + timedelta(hours=1)
    timerange = f"{since:%Y%m%d}-{end_exclusive:%Y%m%d}"
    image_mounts = [
        "-v", f"{data.resolve()}:/data:ro",
        "-v", f"{state.resolve()}:/state",
    ]
    command = [
        "docker", "run", "--rm", "--cap-drop=ALL", "--security-opt=no-new-privileges",
        "-e", "OMP_NUM_THREADS=1", "-e", "OPENBLAS_NUM_THREADS=1", *image_mounts,
        "-v", f"{research_suite.CONFIG.parent.resolve()}:/inputs:ro",
        "-v", f"{results.resolve()}:/results", "-v", f"{config.resolve()}:/model-config.json:ro",
        IMAGE, "backtesting", "--config", "/inputs/config.json", "--config", "/model-config.json",
        "--userdir", "/state", "--datadir", "/data", "--strategy-path", "/inputs/strategies",
        "--strategy", STRATEGY, "--freqaimodel-path", "/inputs/freqaimodels", "--freqaimodel", model,
        "--timerange", timerange, "--fee", str(registration["fee_per_side"]),
        "--data-format-ohlcv", "json", "--cache", "none", "--export", "trades",
        "--backtest-directory", "/results",
    ]
    log_file = workspace / "backtest.log"
    print(f"Training and scoring {model}", flush=True)
    with log_file.open("w") as log:
        outcome = subprocess.run(command, timeout=360, stdout=log, stderr=subprocess.STDOUT)
    log = log_file.read_text()
    expected_windows = (end_exclusive - since).days // plan["prediction_days"]
    if outcome.returncode or log.count("Done training BTC/EUR") != expected_windows:
        print("\n".join(log.splitlines()[-80:]), flush=True)
        raise ValueError(f"{model}: expected {expected_windows} successful fresh training windows")
    result = research_suite.verify(results, registration, dataset)
    predictions = subprocess.check_output(
        [
            "docker", "run", "--rm", "--network=none", "--cap-drop=ALL",
            "--security-opt=no-new-privileges", "--entrypoint", "python",
            "-v", f"{data.resolve()}:/data:ro", "-v", f"{state.resolve()}:/state:ro",
            "-v", f"{Path('scripts/verify_freqai_predictions.py').resolve()}:/checks/verify.py:ro",
            IMAGE, "/checks/verify.py", "/state/models", f"/data/{kraken_archive.CANDLES_FILE}",
            plan["start_date_utc"], plan["end_date_exclusive_utc"],
            str(plan["label_horizon_candles"]), str(plan["prediction_days"]),
        ],
        text=True,
        timeout=120,
    )
    return {**result["strategies"][STRATEGY], "forecast": json.loads(predictions),
            "export_sha256": result["export_sha256"]}


def run(plan_path, work):
    plan = research_suite.load(plan_path)
    exploratory = research_suite.load(Path(plan["classical_registration"]))
    registration = {
        **exploratory,
        "experiment_id": plan["experiment_id"],
        "classification": plan["classification"],
        "start_date_utc": plan["start_date_utc"],
        "end_date_exclusive_utc": plan["end_date_exclusive_utc"],
    }
    source_manifest, source = research_suite.prepare(registration, work)
    since, last = research_suite.window_bounds(registration)
    end_exclusive = last + timedelta(hours=1)
    require((end_exclusive - since).days % plan["prediction_days"] == 0, "Incomplete prediction window")
    rows = research_suite.load(source / kraken_archive.CANDLES_FILE)
    # Backtesting accepts an inclusive stop. FreqAI predictions use an exclusive stop.
    # This shared clipped input makes both final evaluated candles identical.
    limit = int(end_exclusive.timestamp() * 1000)
    earliest_needed = since - timedelta(days=plan["training_days"], hours=72)
    require(rows[0][0] <= int(earliest_needed.timestamp() * 1000)
            and rows[-1][0] >= int(last.timestamp() * 1000), "Incomplete local FreqAI history")
    clipped = kraken_archive.json_bytes([row for row in rows if row[0] < limit])
    data = work / "comparison-data"
    data.mkdir()
    (data / kraken_archive.CANDLES_FILE).write_bytes(clipped)
    data_manifest = {**source_manifest, "ohlcv_sha256": kraken_archive.sha256(clipped)}
    reference = research_suite.run_window(registration, data_manifest, data, work / "classical")
    single_rule = {**registration, "strategies": {STRATEGY: "Registered threshold rule"}}
    evaluations = {
        model: run_model(model, params, plan, single_rule, data, data_manifest, work / model)
        for model, params in plan["models"].items()
    }
    best_classical = max(value["net_return"] for value in reference["strategies"].values())
    best_model = max(value["net_return"] for value in evaluations.values())
    return {
        "experiment_id": plan["experiment_id"],
        "classification": plan["classification"],
        "source_dataset_id": source_manifest["dataset_id"],
        "source_ohlcv_sha256": source_manifest["ohlcv_sha256"],
        "comparison_ohlcv_sha256": data_manifest["ohlcv_sha256"],
        "start_utc": since.isoformat(),
        "end_exclusive_utc": end_exclusive.isoformat(),
        "fee_per_side": registration["fee_per_side"],
        "best_model_minus_best_classical_return": best_model - best_classical,
        "classical": reference["strategies"],
        "models": evaluations,
        "paper_candidates": [],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--workspace", type=Path, required=True)
    args = parser.parse_args()
    outcomes = run(args.plan, args.workspace)
    report = json.dumps(outcomes, indent=2, allow_nan=False) + "\n"
    (args.workspace / "verified-freqai.json").write_text(report)
    print(report, end="")
