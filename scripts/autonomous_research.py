"""One bounded research attempt with durable preregistration and recoverable evidence."""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import signal
import subprocess
from zipfile import BadZipFile

from scripts import kraken_archive as kraken, kraken_history as history, quant_research as engine, research_schedule
from scripts.verify_baseline import require

STATE = Path("research/autonomy/state.json")
LEDGER = Path("research/ledger.json")
MAX_ATTEMPTS = 2


def read(path):
    return json.loads(path.read_text())


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n")
    temporary.replace(path)


def hash_file(path):
    return kraken.sha256(path.read_bytes())


def identity(family, grid):
    return kraken.sha256(kraken.json_bytes({"family": family, "grid": grid}))


def validate_proposal(proposal):
    require(set(proposal) == {"schema_version", "family", "focus", "grid", "hypothesis"}
            and type(proposal["schema_version"]) is int and proposal["schema_version"] == 1, "Unknown proposal schema")
    require(proposal["family"] in engine.FAMILIES and proposal["focus"] in engine.REGIMES,
            "Unsupported family or regime")
    require(isinstance(proposal["hypothesis"], str) and 25 <= len(proposal["hypothesis"]) <= 360,
            "Invalid hypothesis")
    grid = proposal["grid"]
    require(isinstance(grid, list) and 2 <= len(grid) <= 8, "Grid must contain 2–8 parameter sets")
    for item in grid:
        require(isinstance(item, dict) and set(item) == {"lookback", "threshold_bps"}
                and type(item["lookback"]) is int and 12 <= item["lookback"] <= 240
                and type(item["threshold_bps"]) is int and 5 <= item["threshold_bps"] <= 250,
                "Invalid parameter set")
    ordered = sorted(grid, key=lambda row: (row["lookback"], row["threshold_bps"]))
    require(len({(item["lookback"], item["threshold_bps"]) for item in ordered}) == len(ordered),
            "Duplicate parameter sets")
    return {**proposal, "grid": ordered}


def result_path(experiment):
    return Path(f"evidence/{experiment}.json")


def registration_path(experiment):
    return Path(f"research/autonomy/{experiment}.json")


def fingerprints(state):
    return {row["fingerprint"] for row in state["experiments"]}


def reused_grid(state, proposal):
    prior = {
        (params["lookback"], params["threshold_bps"])
        for entry in state["experiments"] if entry["family"] == proposal["family"]
        for params in read(registration_path(entry["experiment_id"]))["grid"]
    }
    return [params for params in proposal["grid"] if (params["lookback"], params["threshold_bps"]) not in prior]


def generator(state):
    used = fingerprints(state)
    reports = [read(result_path(item["experiment_id"])) for item in state["experiments"] if item["status"] == "completed"]
    family_counts = {family: sum(item["family"] == family for item in state["experiments"]) for family in engine.FAMILIES}
    focus_by_family = dict(zip(engine.FAMILIES, ("bull", "sideways", "extreme", "bear"), strict=True))
    preferred = None
    if reports:
        recent = reports[-1]["validation_regimes"]
        available = [label for label, scores in recent.items() if scores["days"] >= 15]
        if available:
            preferred = min(available, key=lambda label: recent[label]["mean_daily_excess_vs_buy_hold"])
    family = min(engine.FAMILIES, key=lambda item: (family_counts[item], focus_by_family[item] != preferred))
    focus = focus_by_family[family]
    previous = next((report for report in reversed(reports) if report["family"] == family), None)
    if previous:
        params = previous["validation_choice"]["parameters"]
        center, width = params["lookback"], params["threshold_bps"]
    else:
        center, width = {"trend": (72, 30), "reversion": (36, 150), "breakout": (48, 25), "momentum": (24, 55)}[family]
    for shift in range(1, engine.MAX_EXPERIMENTS + 2):
        lengths = sorted({max(12, min(240, center + offset * shift)) for offset in (-12, 0, 12)})
        thresholds = sorted({max(5, min(250, width + offset * shift)) for offset in (-10, 10)})
        grid = [{"lookback": lookback, "threshold_bps": threshold}
                for lookback in lengths for threshold in thresholds]
        hypothesis = (
            f"Test whether a {family} rule with {lengths[0]}–{lengths[-1]} hours of memory covers "
            f"execution costs versus cash and matched buy-and-hold, with {focus} attribution."
        )
        grid = reused_grid(state, {"family": family, "grid": grid})
        if len(grid) < 2:
            continue
        proposal = validate_proposal({"schema_version": 1, "family": family, "focus": focus, "grid": grid,
                                      "hypothesis": hypothesis})
        if identity(family, proposal["grid"]) not in used:
            return proposal, {"kind": "deterministic", "validation_weak_regime": preferred,
                              "previous_family_runs": family_counts[family]}
    raise ValueError("Generator exhausted unique bounded grids")


def next_proposal(state):
    seen = state["inbox"]
    inspected = 0
    for path in sorted(Path("research/proposals").glob("*.json")):
        if path.is_symlink() or not path.is_file():
            continue
        with path.open("rb") as proposal_stream:
            raw = proposal_stream.read(4097)
        digest = kraken.sha256(raw)
        if digest in seen:
            continue
        if inspected >= 20:
            break
        inspected += 1
        try:
            require(len(raw) <= 4096, "Proposal exceeds size budget")
            proposal = validate_proposal(json.loads(raw))
            require(reused_grid(state, proposal) == proposal["grid"], "Experiment parameters already registered")
        except (ValueError, KeyError, TypeError) as error:
            seen[digest] = {"status": "rejected", "reason": str(error)[:160]}
            continue
        seen[digest] = {"status": "registered"}
        return proposal, {"kind": "repository_inbox", "path": str(path), "sha256": digest}
    return generator(state)


def load_state():
    return read(STATE) if STATE.exists() else {"schema_version": 1, "experiments": [], "inbox": {}}


def provenance():
    commit = os.getenv("GITHUB_SHA") or subprocess.check_output(
        ["git", "rev-parse", "HEAD"], text=True
    ).strip()
    run = int(os.getenv("GITHUB_RUN_ID", "0")) or None
    attempt = int(os.getenv("GITHUB_RUN_ATTEMPT", "1"))
    owner = f"{run}-{attempt}" if run else "local"
    require(bool(re.fullmatch(r"[a-f0-9]{40}", commit)), "Invalid code provenance")
    return {"commit": commit, "workflow_run": run, "workflow_attempt": attempt, "owner": owner}


def update_ledger(entry, result=None):
    if entry["attempts"][-1]["workflow_run"] is None:
        return
    code = entry["experiment_id"]
    ledger = read(LEDGER)
    previous = ledger["experiments"].get(code, {})
    require(previous.get("result") in (None, result), "Conflicting experiment result")
    ledger["experiments"][code] = {
        "registration": str(registration_path(code)), "result": result,
        "failed_workflow_runs": list(dict.fromkeys(
            attempt["workflow_run"] for attempt in entry["attempts"]
            if attempt["status"] in {"failed", "interrupted"} and attempt["workflow_run"] is not None
        )),
    }
    write(LEDGER, ledger)


def reconcile(state, entry):
    code = entry["experiment_id"]
    result = result_path(code)
    if not result.is_file():
        return False
    report = read(result)
    attempt = entry["attempts"][-1]
    require(all(report[key] == attempt[key] for key in ("commit", "workflow_run", "workflow_attempt"))
            and report["experiment_id"] == code
            and report["registration_sha256"] == entry["registration_sha256"] == hash_file(registration_path(code))
            and report["experiment_fingerprint"] == entry["fingerprint"],
            "Saved result differs from registry")
    entry["status"] = "completed"
    entry["attempts"][-1]["status"] = "completed"
    update_ledger(entry, str(result))
    write(STATE, state)
    return True


def register(state, inputs):
    scheduled_slot = inputs.get("scheduled_slot")
    week = inputs.get("schedule_week")
    if scheduled_slot and any(
        attempt.get("scheduled_slot") == scheduled_slot
        for item in state["experiments"] for attempt in item["attempts"]
    ):
        return None
    pending = next((item for item in state["experiments"] if item["status"] in {"running", "retry"}), None)
    if pending and reconcile(state, pending):
        if week:
            return None
        pending = None
    if pending and pending["status"] == "running":
        active = pending["attempts"][-1]
        if active["owner"] == inputs["owner"]:
            return pending
        active["status"] = "interrupted"
        pending["status"] = "retry"
    if pending and len(pending["attempts"]) >= MAX_ATTEMPTS:
        pending["status"] = "failed"
        update_ledger(pending)
        if week:
            write(STATE, state)
            return None
        pending = None
    if pending is None:
        if week and any(
            item.get("registration_week") == week or any(
                attempt.get("schedule_week") == week and attempt["status"] == "completed"
                for attempt in item["attempts"]
            )
            for item in state["experiments"]
        ):
            return None
        index = len(state["experiments"])
        if index >= engine.MAX_EXPERIMENTS:
            write(STATE, state)
            return None
        proposal, source = next_proposal(state)
        code = f"QL-AUTO-{index+1:03}"
        fingerprint = identity(proposal["family"], proposal["grid"])
        plan = {**proposal, "experiment_id": code, "experiment_fingerprint": fingerprint,
                "source": source, "dataset_id": read(history.MANIFEST)["dataset_id"],
                "train": engine.TRAIN, "validation": engine.VALIDATION,
                "test": engine.TEST_EDGES[index:index+2],
                "costs_per_side": engine.costs_per_side(),
                "inference_budget": 2 * engine.MAX_EXPERIMENTS}
        write(registration_path(code), plan)
        pending = {"experiment_id": code, "family": proposal["family"], "fingerprint": fingerprint,
                   "registration_sha256": hash_file(registration_path(code)), "attempts": []}
        if week:
            pending["registration_week"] = week
        state["experiments"].append(pending)
    pending["status"] = "running"
    pending["attempts"].append({**inputs, "status": "running"})
    update_ledger(pending)
    write(STATE, state)
    return pending


class ExecutionDeadlineExceeded(RuntimeError):
    pass


@contextmanager
def execution_deadline(seconds):
    if seconds is None:
        yield
        return

    def expired(signum, frame):
        raise ExecutionDeadlineExceeded("Research execution deadline exceeded")

    previous = signal.signal(signal.SIGALRM, expired)
    try:
        signal.alarm(seconds)
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)


def execute(state, inputs, directory, timeout=None):
    entry = next((row for row in state["experiments"] if row["status"] == "running"), None)
    if entry is None:
        return {"status": "no_pending_execution"}
    if reconcile(state, entry):
        return {"status": "recovered_report", "experiment_id": entry["experiment_id"]}
    attempt = entry["attempts"][-1]
    require(attempt["owner"] == inputs["owner"], "Attempt was registered by another runner")
    code = entry["experiment_id"]
    try:
        path = registration_path(code)
        registration_hash = hash_file(path)
        require(registration_hash == entry["registration_sha256"], "Preregistration changed")
        plan = read(path)
        proposal = {key: plan[key] for key in ("schema_version", "family", "focus", "grid", "hypothesis")}
        validated = validate_proposal(proposal)
        require(plan["experiment_id"] == code and plan["family"] == entry["family"]
                and plan["grid"] == validated["grid"]
                and plan["experiment_fingerprint"] == entry["fingerprint"] == identity(plan["family"], plan["grid"]),
                "Registered parameters differ from journal")
        require(plan["costs_per_side"] == engine.costs_per_side(), "Registered costs differ from research engine")
        manifest = read(history.MANIFEST)
        index = int(code.rsplit("-", 1)[-1]) - 1
        require(plan["dataset_id"] == manifest["dataset_id"]
                and list(plan["train"]) == list(engine.TRAIN) and list(plan["validation"]) == list(engine.VALIDATION)
                and list(plan["test"]) == list(engine.TEST_EDGES[index:index+2])
                and plan["inference_budget"] == 2 * engine.MAX_EXPERIMENTS, "Exclusive research split mismatch")
        with execution_deadline(timeout):
            if not (directory / manifest["dataset_id"]).is_dir():
                history.build(directory)
            data = history.pinned(directory, manifest)
            result = engine.evaluate(plan, engine.Market(data))
        registered_commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        report = {"experiment_id": code, "experiment_fingerprint": entry["fingerprint"],
                  "registration_sha256": registration_hash, "registration_commit": registered_commit,
                  "commit": inputs["commit"], "workflow_run": inputs["workflow_run"],
                  "workflow_attempt": inputs["workflow_attempt"], "dataset_id": manifest["dataset_id"],
                  "ohlcv_sha256": manifest["ohlcv_sha256"], "family": plan["family"], "hypothesis": plan["hypothesis"],
                  "test": plan["test"], "python": os.sys.version.split()[0], **result}
        write(result_path(code), report)
    except (OSError, ValueError, KeyError, RuntimeError, BadZipFile, EOFError, subprocess.SubprocessError) as error:
        attempt["status"] = "failed"
        attempt["error"] = f"{type(error).__name__}: {error}"[:240]
        entry["status"] = "retry" if len(entry["attempts"]) < MAX_ATTEMPTS else "failed"
        update_ledger(entry)
        write(STATE, state)
        return {"status": entry["status"], "experiment_id": code, "error": attempt["error"]}
    reconcile(state, entry)
    return {key: report[key] for key in ("experiment_id", "family", "decision", "test_metrics", "buy_hold")}


def handoff():
    state = load_state()
    terminal = len(state["experiments"]) >= engine.MAX_EXPERIMENTS and all(
        item["status"] in {"completed", "failed"} for item in state["experiments"]
    )
    pending = next((item for item in state["experiments"] if item["status"] in {"retry", "running"}), None)
    if pending:
        return {"state": "registered", "registration": str(registration_path(pending["experiment_id"])),
                "experiment_id": pending["experiment_id"], "attempt_count": len(pending["attempts"])}
    if terminal:
        return {"state": "historical_test_budget_exhausted"}
    proposal, source = next_proposal(state)
    return {"state": "preregistration_required", **proposal, "source": source,
            "dataset": str(history.MANIFEST), "confirmation": "research/QL-CONFIRMATION-001.json"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("register", "execute", "review"))
    parser.add_argument("--data", type=Path, default=Path("user_data/data/kraken/autonomy"))
    parser.add_argument("--schedule")
    parser.add_argument("--created-at", type=datetime.fromisoformat)
    parser.add_argument("--timeout", type=int, default=480)
    args = parser.parse_args()
    state = load_state()
    if args.stage == "register":
        if args.created_at is None or args.created_at.utcoffset() is None:
            parser.error("register requires a timezone-aware --created-at from GitHub Actions")
        scheduled = research_schedule.slot(args.schedule, args.created_at, datetime.now(timezone.utc))
        output = register(state, {**provenance(), **scheduled}) if scheduled else None
    elif args.stage == "execute":
        if args.timeout <= 0:
            parser.error("--timeout must be positive")
        output = execute(state, provenance(), args.data, args.timeout)
    else:
        output = handoff()
    print(json.dumps(output, indent=2, allow_nan=False))
    if args.stage == "execute" and output.get("status") in {"failed", "retry"}:
        raise SystemExit(1)
