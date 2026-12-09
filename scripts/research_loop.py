"""Generate one reproducible research handoff, optionally replaying a registered plan."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

LEDGER = Path("research/ledger.json")
REPOSITORY = "https://github.com/titanfit102-bit/QuantLab"
REPLAYS = {
    "QL-EXPLORATORY-001": ("scripts.research_suite", "results/verified-research.json"),
    "QL-VALIDATION-001": ("scripts.scientific_validation", "verified-validation.json"),
    "QL-FREQAI-001": ("scripts.freqai_suite", "verified-freqai.json"),
}


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, value):
    pending = path.with_suffix(".tmp")
    pending.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    pending.replace(path)


def run_url(run_id):
    return f"{REPOSITORY}/actions/runs/{run_id}"


def review(ledger):
    reports = {}
    evidence = {}
    for experiment_id, entry in ledger["experiments"].items():
        item = {"failed_run_urls": [run_url(run) for run in entry["failed_workflow_runs"]]}
        registration = entry.get("registration")
        if registration:
            item["registration_sha256"] = digest(Path(registration))
            if read(Path(registration))["experiment_id"] != experiment_id:
                raise ValueError(f"{experiment_id}: registration ID mismatch")
        if entry["result"] is None:
            item["state"] = "pending"
        else:
            path = Path(entry["result"])
            report = read(path)
            run_id, commit = report["workflow_run"], report["commit"]
            if (report.get("experiment_id", experiment_id) != experiment_id
                    or type(run_id) is not int or run_id < 1
                    or not re.fullmatch(r"[a-f0-9]{40}", commit)):
                raise ValueError(f"{experiment_id}: invalid run provenance")
            if registration and report["registration_sha256"] != item["registration_sha256"]:
                raise ValueError(f"{experiment_id}: report and registration hashes disagree")
            item.update(
                state="verified_report",
                report_path=entry["result"],
                report_sha256=digest(path),
                run_url=run_url(run_id),
                commit=commit,
            )
            reports[experiment_id] = report
        evidence[experiment_id] = item
    return evidence, reports


def propose(reports):
    validation = reports.get("QL-VALIDATION-001")
    if validation is None:
        return {
            "proposal_id": "QL-RESOLVE-VALIDATION-001",
            "state": "preregistration_required",
            "hypothesis": "Chronological diagnostics can be reproduced on the pinned dataset.",
            "experiment_to_review": "QL-VALIDATION-001",
        }
    comparisons = validation["paired_daily_bootstrap"]
    benchmark = validation["fixed_rule_and_benchmark_test_returns"]
    meets_retrospective_criteria = [
        name for name, result in comparisons.items()
        if result["p_holm"] <= 0.05 and result["mean_daily_excess"] > 0
    ]
    question = (
        "Does a frozen point-in-time rule beat both cash and matched-exposure buy-and-hold "
        "after registered costs on a chronologically later untouched Kraken dataset?"
    )
    return {
        "proposal_id": "QL-CONFIRMATION-PROPOSAL-001",
        "state": "awaiting_untouched_data",
        "registration": "research/QL-CONFIRMATION-001.json",
        "hypothesis": question,
        "data_requirements": "An untouched period after all exploratory and retrospective data, with a pinned official source.",
        "pre_registration_requirements": [
            "Freeze one rule, its parameters and the evaluation window before results are available.",
            "Predefine costs, minimum evidence and significance thresholds against both benchmarks.",
            "Compare trading, benchmark and zero-forecast alternatives when testing a model.",
        ],
        "evidence": {
            "retrospective_days": validation["nonoverlapping_test_days"],
            "walk_forward_selected_return": validation["walk_forward_selected_return"],
            "cash_return": benchmark["cash"],
            "buy_hold_return": benchmark["buy_hold"],
            "positive_holm_adjusted_comparisons": meets_retrospective_criteria,
        },
    }


def cycle(workspace, replay=None):
    workspace.mkdir(parents=True, exist_ok=False)
    ledger = read(LEDGER)
    evidence, reports = review(ledger)
    execution = None
    if replay:
        registration = ledger["experiments"][replay]["registration"]
        module, result_file = REPLAYS[replay]
        record = {"experiment_id": replay, "registration_sha256": digest(Path(registration))}
        write(workspace / "registered-execution.json", record)
        with (workspace / "replay.log").open("w") as log:
            try:
                result = subprocess.run(
                    [sys.executable, "-m", module, registration, "--workspace",
                     str(workspace / "replay")],
                    stdout=log, stderr=subprocess.STDOUT, timeout=600,
                )
                execution = {**record, "state": "completed" if result.returncode == 0 else "failed",
                             "exit_code": result.returncode}
                if result.returncode == 0:
                    path = workspace / "replay" / result_file
                    replay_report = read(path)
                    if replay_report["experiment_id"] != replay:
                        raise ValueError("Replay returned the wrong experiment")
                    reports[replay] = replay_report
                    execution["result_sha256"] = digest(path)
                    execution["result_path"] = str(path.relative_to(workspace))
            except subprocess.TimeoutExpired:
                execution = {**record, "state": "timeout"}
    report = {
        "schema_version": 1,
        "mode": "paper_research",
        "evidence": evidence,
        "current_execution": execution,
        "next_proposal": propose(reports),
        "paper_candidates": reports.get("QL-CONFIRMATION-001", {}).get("paper_candidates", []),
    }
    write(workspace / "agent-handoff.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--replay", choices=REPLAYS)
    args = parser.parse_args()
    outcome = cycle(args.workspace, args.replay)
    print(json.dumps(outcome, indent=2, allow_nan=False))
    if args.replay and outcome["current_execution"]["state"] != "completed":
        raise SystemExit(1)
