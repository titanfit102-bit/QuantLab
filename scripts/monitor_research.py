"""Summarize published evidence and audit scheduled runs without executing research."""

import argparse
from datetime import datetime, time, timedelta, timezone
import json
import os
from pathlib import Path
import re
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from scripts import autonomous_research as autonomy, confirmation_release as confirmation
from scripts import research_loop, research_schedule

RESEARCH_STEP = "Register, execute and publish one scheduled attempt"


def published_state(evidence, reports, revision):
    states = autonomy.load_state()["experiments"]
    confirmation_state = (research_loop.read(confirmation.STATE)["attempts"]
                          if confirmation.STATE.exists() else [])
    attempts = {
        **{entry["experiment_id"]: entry["attempts"] for entry in states},
        confirmation.EXPERIMENT: confirmation_state,
    }
    results = []
    for code, report in reports.items():
        if code.startswith("QL-AUTO-"):
            scenarios = [("Base", report["test_metrics"], report["buy_hold"], report["cash_return"])]
            if "stress" in report:
                stress = report["stress"]
                scenarios.append(("20 bps", stress["strategy"], stress["buy_hold"], report["cash_return"]))
            decision = report["decision"]
        elif code == confirmation.EXPERIMENT:
            plan = research_loop.read(confirmation.confirmatory.REGISTRATION)
            scenarios = [(f"{slippage} bps", metrics[plan["strategy"]], metrics["buy_hold"],
                          metrics["cash"]["net_return"]) for slippage, metrics in report["outcomes"].items()]
            decision = "confirmation_qualified" if report["paper_candidates"] else "confirmation_not_qualified"
        else:
            continue
        meta = evidence[code]
        for label, strategy, hold, cash in scenarios:
            results.append({
                "experiment": code, "scenario": label, "strategy": strategy["net_return"],
                "buy_hold": hold["net_return"], "cash": cash, "decision": decision,
                "run": report["workflow_run"], "run_url": meta["run_url"],
                "report_url": f"{research_loop.REPOSITORY}/blob/{revision}/{meta['report_path']}" if revision else None,
            })
    return {
        "revision": revision, "attempts": attempts, "results": results,
        "confirmation": evidence[confirmation.EXPERIMENT]["state"],
        "unlinked": [code for code, item in evidence.items() if item["state"] == "pending" and
                     (confirmation.RESULT if code == confirmation.EXPERIMENT else Path(f"evidence/{code}.json")).is_file()],
    }


def read_actions(path):
    root = os.environ["GITHUB_API_URL"]
    repository = os.environ["GITHUB_REPOSITORY"]
    request = Request(f"{root}/repos/{repository}/actions/{path}", headers={
        "Authorization": "Bearer " + os.environ["QUANTLAB_MONITOR_TOKEN"],
        "Accept": "application/vnd.github+json",
    })
    with urlopen(request, timeout=10) as response:
        return json.load(response)


def inspect_week(state, now, read_api):
    monday = now.date() - timedelta(days=now.weekday())
    query = urlencode({"event": "schedule", "branch": "main", "created": f">={monday}", "per_page": 100})
    listing = read_api(f"workflows/autonomous-research.yml/runs?{query}")
    runs = listing["workflow_runs"]
    if listing["total_count"] > len(runs):
        raise ValueError("Incomplete scheduled run listing")
    findings, slots, weekly_runs = [], [], set()

    def finding(message, run=None):
        findings.append({"message": message, "url": research_loop.run_url(run) if run is not None else None})

    starts = [("Martë", 1, time(6, 26), research_schedule.PRIMARY),
              ("Mërkurë", 2, time(6, 43), research_schedule.BACKUP)]
    explicit_titles = {f"QuantLab research · {cron}" for _, _, _, cron in starts}
    for label, offset, clock, cron in starts:
        start = datetime.combine(monday + timedelta(days=offset), clock, timezone.utc)
        stop = start + research_schedule.WINDOW
        selected = []
        for run in runs:
            title = run.get("display_title")
            created = datetime.fromisoformat(run["created_at"])
            started = datetime.fromisoformat(run["run_started_at"]) if run.get("run_started_at") else created
            matches_cron = title not in explicit_titles or title == f"QuantLab research · {cron}"
            if matches_cron and start <= created <= started < stop:
                selected.append(run)
        slot = {"label": label, "runs": [research_loop.run_url(run["id"]) for run in selected]}
        slots.append(slot)
        if not selected and now >= stop:
            finding(f"{label}: mungon një nisje e regjistruar brenda dritares UTC.")
        weekly_runs.update(run["id"] for run in selected)

    # Include late runs in the diagnosis without counting them as valid launches.
    for run in runs:
        created = datetime.fromisoformat(run["created_at"])
        if (created.weekday() in (1, 2) or run.get("display_title") in explicit_titles) and run["id"] not in weekly_runs:
            finding("Nisje jashtë dritares së planifikuar.", run["id"])
            weekly_runs.add(run["id"])

    relevant = {run["id"]: run for run in runs if run["id"] in weekly_runs}
    research_jobs = []
    for run_id, run in sorted(relevant.items()):
        # A GitHub rerun can skip research by design. Inspect the original scheduled attempt.
        listing = read_api(f"runs/{run_id}/attempts/1/jobs?per_page=100")
        jobs = listing["jobs"]
        if listing["total_count"] > len(jobs):
            raise ValueError("Incomplete scheduled job listing")
        job = next((item for item in jobs if item["name"] == "research"), None)
        url = research_loop.run_url(run_id)
        if job is None:
            message = ("Job-i research mungon." if run["status"] == "completed"
                       else "Job-i research ende nuk është regjistruar.")
            finding(message, run_id)
        else:
            url += f"/job/{job['id']}"
            if job["conclusion"] == "skipped":
                message = "Job-i research u anashkalua."
                finding(message, run_id)
            else:
                step = next((item for item in job["steps"] if item["name"] == RESEARCH_STEP), None)
                if step and step.get("started_at") and step["conclusion"] != "skipped":
                    outcome = step["conclusion"] or step["status"]
                    message = f"Hapi kërkimor nisi · {outcome}."
                    if step["conclusion"] != "success":
                        finding(message, run_id)
                else:
                    message = "Job-i research u regjistrua, por nisja e hapit kërkimor nuk u provua."
                    finding(message, run_id)
        research_jobs.append({"message": message, "url": url})

    pending = {}
    for code, attempts in state["attempts"].items():
        for attempt in attempts:
            run = attempt.get("workflow_run")
            if run is not None and attempt.get("schedule_week") == monday.isoformat():
                weekly_runs.add(run)
                if attempt["status"] in {"interrupted", "failed"}:
                    finding(f"{code}: përpjekja u shënua {attempt['status']} në ditar.", run)
        if attempts and attempts[-1]["status"] == "running":
            pending[attempts[-1].get("workflow_run")] = code

    for run_id in sorted((weekly_runs | pending.keys()) - {None}):
        run = relevant.get(run_id) or read_api(f"runs/{run_id}")
        conclusion = run["conclusion"]
        if run["status"] != "completed":
            finding("GitHub ende e shënon ekzekutimin aktiv ose në pritje.", run_id)
        elif conclusion != "success":
            finding(f"Ekzekutimi përfundoi me gjendjen {conclusion}.", run_id)
        if run_id in pending or conclusion != "success":
            artifacts = read_api(f"runs/{run_id}/artifacts?name=quantlab-recovery-{run_id}&per_page=1")
            if artifacts["total_count"]:
                finding("GitHub liston një patch rikuperimi për publikimin. Kontrollo disponueshmërinë.", run_id)
            elif run_id in pending and run["status"] == "completed":
                finding(f"{pending[run_id]}: ditari mbetet i hapur, pa rezultat të lidhur ose patch të listuar.", run_id)

    for code in state["unlinked"]:
        finding(f"{code}: skedari i provës ekziston, por rezultati mungon në ledger.")
    return {"week": monday.isoformat(), "slots": slots, "findings": findings,
            "research_jobs": research_jobs, "runs": sorted(weekly_runs),
            "status": "attention" if findings else "ok"}


def weekly_markdown(state, watch):
    lines = [f"# QuantLab · Java UTC nga {watch['week']}", "", f"Gjendja e monitorimit: **{watch['status']}**", ""]
    for slot in watch["slots"]:
        links = ", ".join(f"[Workflow]({url})" for url in slot["runs"]) or "Asnjë nisje e gjetur"
        lines.append(f"- {slot['label']} — {links}")
    if watch["research_jobs"]:
        lines.extend(["", "## Job-et kërkimore", ""])
        for job in watch["research_jobs"]:
            lines.append(f"- {job['message']} [Prova]({job['url']})")
    lines.extend(["", "## Rezultatet e publikuara këtë javë", ""])
    results = [result for result in state["results"] if result["run"] in watch["runs"]]
    if results:
        lines.extend(["| Eksperimenti | Skenari | Strategjia | Buy & Hold | Cash | Vendimi | Provat |",
                      "| --- | --- | ---: | ---: | ---: | --- | --- |"])
        for result in results:
            lines.append(
                f"| {result['experiment']} | {result['scenario']} | {result['strategy']:+.2%} | "
                f"{result['buy_hold']:+.2%} | {result['cash']:+.2%} | {result['decision']} | "
                f"[Ekzekutimi]({result['run_url']}) · [Raporti]({result['report_url']}) |")
    else:
        lines.append("Asnjë rezultat i ri i lidhur me ekzekutimet e identifikuara.")
    lines.extend(["", "## Gjetjet", ""])
    if not watch["findings"]:
        lines.append("Nuk u gjetën probleme në burimet e kontrolluara.")
    for entry in watch["findings"]:
        link = f" [Prova]({entry['url']})" if entry["url"] else ""
        lines.append(f"- {entry['message']}{link}")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--cycle-status", choices=("success", "failure", "cancelled", "skipped"))
    parser.add_argument("--watchdog", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-f0-9]{40}", args.revision):
        parser.error("--revision must be a Git commit SHA")
    from scripts import build_dashboard

    evidence, reports = research_loop.review(research_loop.read(research_loop.LEDGER))
    state = published_state(evidence, reports, args.revision)
    now = datetime.now(timezone.utc)
    watch = None
    if args.watchdog:
        try:
            watch = inspect_week(state, now, read_actions)
        except (OSError, ValueError, KeyError) as error:
            watch = {"week": (now.date() - timedelta(days=now.weekday())).isoformat(),
                     "slots": [], "research_jobs": [], "runs": [], "status": "unknown", "findings": [{
                         "message": f"Kontrolli i GitHub nuk u plotësua ({type(error).__name__}).",
                         "url": None,
                     }]}
        summary = weekly_markdown(state, watch)
    else:
        summary = f"## QuantLab · Paneli\n\nSnapshot i publikuar: `{args.revision}`\n"
        if args.cycle_status:
            summary += f"\nGjendja e hapit kërkimor: **{args.cycle_status}**. Shih panelin te artefaktet e këtij ekzekutimi.\n"
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "summary.md").write_text(summary)
    build_dashboard.build(args.output / "index.html", state=state, watch=watch, cycle_status=args.cycle_status)
    if summary_path := os.getenv("GITHUB_STEP_SUMMARY"):
        with Path(summary_path).open("a") as stream:
            stream.write(summary)
    if watch and watch["status"] != "ok":
        print("::error::QuantLab watchdog requires attention. See the run summary.")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
