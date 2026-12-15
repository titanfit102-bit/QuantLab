"""Discover and run the frozen confirmation once the official quarter exists."""

from argparse import ArgumentParser
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.error import HTTPError

from scripts import autonomous_research as autonomy, confirmatory, kraken_archive as kraken, research_suite
from scripts.verify_baseline import require

FROZEN_HASH = "37dd5bb6e9f1d704d7d9bf1d0c389a226fe4a99220dad98ec78d86fd41691fcb"
EXPERIMENT = "QL-CONFIRMATION-001"
RESULT = Path("evidence/QL-CONFIRMATION-001.json")
STATE = Path("research/autonomy/confirmation-state.json")


def availability(plan, today):
    if today < date.fromisoformat(plan["end_date_exclusive_utc"]):
        return "period_incomplete"
    url = f"{kraken.BASE_URL}Kraken_OHLCVT_{plan['quarter']}.zip"
    try:
        with kraken.request(url, method="HEAD") as reply:
            require(reply.status == 200 and reply.headers.get("ETag", "").startswith('"'),
                    "Unexpected official archive response")
    except HTTPError as error:
        if error.code == 404:
            return "waiting_for_kraken"
        raise
    return "available"


def register(identity=None):
    require(autonomy.hash_file(confirmatory.REGISTRATION) == FROZEN_HASH, "Frozen registration was modified")
    if RESULT.exists():
        registered = autonomy.read(autonomy.LEDGER)["experiments"][EXPERIMENT]["result"]
        return "already_recorded" if registered == str(RESULT) else "ready"
    plan = autonomy.read(confirmatory.REGISTRATION)
    readiness = availability(plan, datetime.now(timezone.utc).date())
    if readiness != "available":
        return readiness
    state = autonomy.read(STATE) if STATE.exists() else {"attempts": []}
    if identity is None:
        identity = autonomy.provenance()
    if state["attempts"] and state["attempts"][-1]["owner"] == identity["owner"]:
        return "ready" if state["attempts"][-1]["status"] == "running" else "attempt_already_used"
    if state["attempts"] and state["attempts"][-1]["status"] == "running":
        state["attempts"][-1]["status"] = "interrupted"
    if len(state["attempts"]) >= autonomy.MAX_ATTEMPTS:
        autonomy.write(STATE, state)
        return "retry_budget_exhausted"
    state["attempts"].append({**identity, "status": "running"})
    autonomy.write(STATE, state)
    return "ready"


def execute(workspace):
    require(autonomy.hash_file(confirmatory.REGISTRATION) == FROZEN_HASH, "Frozen registration was modified")
    identity = autonomy.provenance()
    require(identity["workflow_run"] is not None, "Durable confirmation requires a GitHub Actions run")
    if RESULT.exists():
        return reconcile()
    else:
        state = autonomy.read(STATE)
        attempt = state["attempts"][-1]
        require(attempt["owner"] == identity["owner"] and attempt["status"] == "running",
                "Confirmation is not registered for this attempt")
        plan = autonomy.read(confirmatory.REGISTRATION)
        workspace.mkdir(parents=True, exist_ok=True)
        try:
            location = kraken.build(plan["quarter"], workspace / "data")
            manifest = autonomy.read(location / "manifest.json")
            manifest_path = Path(plan["dataset_manifest"])
            if manifest_path.exists():
                require(autonomy.read(manifest_path) == manifest, "Confirmation archive changed")
            else:
                autonomy.write(manifest_path, manifest)
            result = confirmatory.execute(plan, workspace, cached_source=location)
            report = {**result, "commit": identity["commit"], "workflow_run": identity["workflow_run"],
                      "workflow_attempt": identity["workflow_attempt"], "ohlcv_sha256": manifest["ohlcv_sha256"],
                      "dataset_manifest_sha256": autonomy.hash_file(manifest_path),
                      "config_sha256": autonomy.hash_file(research_suite.CONFIG),
                      "freqtrade_image": research_suite.IMAGE, "source_member_sha256": manifest["source_member_sha256"]}
            autonomy.write(RESULT, report)
        except Exception as error:
            attempt["status"] = "failed"
            attempt["error"] = f"{type(error).__name__}: {error}"[:240]
            autonomy.write(STATE, state)
            raise
    return reconcile()


def reconcile(recovery_week=None):
    require(autonomy.hash_file(confirmatory.REGISTRATION) == FROZEN_HASH, "Frozen registration was modified")
    report = autonomy.read(RESULT)
    state = autonomy.read(STATE)
    attempt = state["attempts"][-1]
    require(report["experiment_id"] == EXPERIMENT and report["registration_sha256"] == FROZEN_HASH
            and all(report[key] == attempt[key] for key in ("commit", "workflow_run", "workflow_attempt"))
            and type(report["workflow_run"]) is int, "Stored confirmation has invalid provenance")
    state["attempts"][-1]["status"] = "completed"
    if recovery_week:
        attempt["recovery_week"] = recovery_week
    if report["workflow_run"] is not None:
        ledger = autonomy.read(autonomy.LEDGER)
        entry = ledger["experiments"][EXPERIMENT]
        require(entry["result"] in (None, str(RESULT)), "Conflicting confirmation evidence")
        require(autonomy.hash_file(Path(entry["registration"])) == FROZEN_HASH, "Ledger points to an invalid registration")
        entry["result"] = str(RESULT)
        entry["failed_workflow_runs"] = list(dict.fromkeys(
            item["workflow_run"] for item in state["attempts"]
            if item["status"] in {"failed", "interrupted"} and item["workflow_run"] is not None
        ))
        autonomy.write(autonomy.LEDGER, ledger)
    autonomy.write(STATE, state)
    return "recorded"


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("register", "execute"))
    parser.add_argument("--workspace", type=Path, required=True)
    args = parser.parse_args()
    print(register() if args.stage == "register" else execute(args.workspace))
