"""Coordinate scheduled research and frozen confirmation before starting any execution."""

import argparse
from datetime import datetime, timedelta, timezone
from functools import lru_cache
import json
import os
import sys
from urllib.request import Request, urlopen

from scripts import autonomous_research as autonomy, confirmation_release as confirmation, research_schedule
from scripts.verify_baseline import require


def utc_week(value):
    day = datetime.fromisoformat(value).astimezone(timezone.utc).date()
    return date_week(day)


def date_week(day):
    return (day - timedelta(days=day.weekday())).isoformat()


def github_read(path):
    base = os.environ["GITHUB_API_URL"]
    repository = os.environ["GITHUB_REPOSITORY"]
    request = Request(f"{base}/repos/{repository}/actions/runs/{path}", headers={
        "Authorization": "Bearer " + os.environ["QUANTLAB_PUBLISH_TOKEN"],
        "Accept": "application/vnd.github+json",
    })
    with urlopen(request, timeout=15) as response:
        return json.load(response)


def prepare(inputs, read_api, confirmation_only=False):
    state = autonomy.load_state()
    historical = state["experiments"]
    confirmation_state = autonomy.read(confirmation.STATE) if confirmation.STATE.exists() else {"attempts": []}
    confirmation_attempts = confirmation_state["attempts"]
    week, slot = inputs["schedule_week"], inputs["scheduled_slot"]

    pending = next((entry for entry in historical if entry["status"] in {"running", "retry"}), None)
    if pending and autonomy.result_path(pending["experiment_id"]).exists():
        pending["attempts"][-1]["recovery_week"] = week
        autonomy.reconcile(state, pending)
        return "none", "Recovered committed historical result"
    if confirmation.RESULT.exists():
        ledger_entry = autonomy.read(autonomy.LEDGER)["experiments"][confirmation.EXPERIMENT]
        if ledger_entry["result"] != str(confirmation.RESULT) or (
            confirmation_attempts and confirmation_attempts[-1]["status"] != "completed"
        ):
            confirmation.reconcile(recovery_week=week)
            return "none", "Recovered committed confirmation result"

    journals = [entry["attempts"] for entry in historical] + [confirmation_attempts]
    if any(attempt.get("scheduled_slot") == slot for attempts in journals for attempt in attempts):
        return "none", "UTC slot already used"

    pending_confirmation = not confirmation.RESULT.exists() and bool(confirmation_attempts) and (
        confirmation_attempts[-1]["status"] == "running"
        or (confirmation_attempts[-1]["status"] == "failed"
            and len(confirmation_attempts) < autonomy.MAX_ATTEMPTS)
    )
    active = confirmation_attempts if pending_confirmation else pending["attempts"] if pending else None
    require(not (pending_confirmation and pending), "Both research lanes have pending attempts. Review journals.")

    def attempt_week(attempt):
        if "recovery_week" in attempt:
            return attempt["recovery_week"]
        if "schedule_week" in attempt:
            return attempt["schedule_week"]
        run = attempt["workflow_run"]
        require(type(run) is int and run > 0, "Legacy attempt lacks a GitHub run ID")
        record = read_api(f"{run}/attempts/{attempt['workflow_attempt']}")
        return utc_week(record.get("run_started_at") or record["created_at"])

    for attempts in journals:
        if attempts and attempts is not active and attempt_week(attempts[-1]) == week:
            return "none", "UTC week already used"

    if active and active[-1]["status"] == "running":
        attempt = active[-1]
        run = attempt["workflow_run"]
        require(type(run) is int and run > 0, "Interrupted attempt lacks a GitHub run ID")
        record = read_api(f"{run}/attempts/{attempt['workflow_attempt']}")
        if record["status"] != "completed":
            return "none", "Prior attempt is still running"
        artifacts = read_api(f"{run}/artifacts?name=quantlab-recovery-{run}&per_page=1")
        if artifacts["total_count"]:
            raise RuntimeError(f"Run {run} has a recovery patch. Review it before retrying execution.")
        if record.get("conclusion") == "success":
            raise RuntimeError(f"Run {run} succeeded but its journal is still pending. Review it before retrying.")

    if pending_confirmation:
        status = confirmation.register(inputs)
        return ("confirmation" if status == "ready" else "none"), status
    if pending:
        if confirmation_only:
            return "none", "Historical retry already pending"
        entry = autonomy.register(state, inputs)
        return ("historical", entry["experiment_id"]) if entry else ("none", "Historical recovery complete")
    if not confirmation.RESULT.exists():
        status = confirmation.register(inputs)
        if status == "ready":
            return "confirmation", status
    if confirmation_only:
        return "none", "Confirmation unavailable or already recorded"
    entry = autonomy.register(state, inputs)
    return ("historical", entry["experiment_id"]) if entry else ("none", "No research allocation available")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--schedule")
    mode.add_argument("--confirmation-only", action="store_true")
    args = parser.parse_args()
    read_api = lru_cache(maxsize=None)(github_read)
    inputs = autonomy.provenance()
    require(inputs["workflow_run"] is not None, "A GitHub Actions run is required")
    run = read_api(str(inputs["workflow_run"]))
    now = datetime.now(timezone.utc)
    if args.schedule:
        metadata = research_schedule.slot(args.schedule, datetime.fromisoformat(run["created_at"]), now)
    else:
        week = date_week(now.date())
        metadata = ({"schedule_week": week, "scheduled_slot": f"manual:{inputs['workflow_run']}"}
                    if utc_week(run["created_at"]) == week else None)
    if metadata is None:
        print("Outside the allowed UTC slot", file=sys.stderr)
        print("none")
        return
    action, detail = prepare({**inputs, **metadata}, read_api, args.confirmation_only)
    print(detail, file=sys.stderr)
    print(action)


if __name__ == "__main__":
    main()
