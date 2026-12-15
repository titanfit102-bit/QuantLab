from datetime import datetime
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import URLError

from scripts import monitor_research as monitor, research_loop


ROOT = Path(__file__).resolve().parents[1]
NOW = datetime.fromisoformat("2026-12-17T07:17:00+00:00")
REVISION = "a" * 40


def scheduled_run(run, created, conclusion="success", status="completed"):
    return {"id": run, "created_at": created, "conclusion": conclusion, "status": status}


TUESDAY = scheduled_run(101, "2026-12-15T06:26:10Z")
WEDNESDAY = scheduled_run(102, "2026-12-16T06:43:20Z")


def jobs_path(run):
    return f"runs/{run}/attempts/1/jobs?per_page=100"


def research_job(run, *, conclusion="success", steps=None):
    if steps is None:
        steps = [{"name": monitor.RESEARCH_STEP, "status": "completed", "conclusion": conclusion,
                  "started_at": "2026-12-15T06:30:00Z"}]
    return {"total_count": 1, "jobs": [{"name": "research", "id": run + 1000,
                                        "conclusion": conclusion, "steps": steps}]}


class WatchdogTests(unittest.TestCase):
    def setUp(self):
        self.state = {"attempts": {}, "unlinked": [], "results": []}

    def inspect(self, runs, more=None):
        lookup = more or {}

        def api(path):
            if path.startswith("workflows/autonomous-research.yml/runs?"):
                self.assertIn("event=schedule", path)
                self.assertIn("branch=main", path)
                self.assertIn("2026-12-14", path)
                return {"total_count": len(runs), "workflow_runs": runs}
            if path not in lookup:
                for run in runs:
                    if path == jobs_path(run["id"]):
                        return research_job(run["id"])
            return lookup[path]

        return monitor.inspect_week(self.state, NOW, api)

    def test_normal_week_accepts_completed_backup_noop(self):
        watch = self.inspect([TUESDAY, WEDNESDAY])
        self.assertEqual(watch["status"], "ok")
        self.assertEqual(watch["runs"], [101, 102])
        self.assertEqual(watch["findings"], [])
        self.assertEqual(len(watch["slots"]), 2)
        self.assertIn("Hapi kërkimor nisi", watch["research_jobs"][0]["message"])

    def test_scheduled_workflow_success_does_not_prove_research_started(self):
        primary = {**TUESDAY, "run_attempt": 2}
        for jobs, message in (
            ({"total_count": 0, "jobs": []}, "research mungon"),
            (research_job(101, conclusion="skipped"), "research u anashkalua"),
            (research_job(101, conclusion="failure", steps=[]), "nisja e hapit kërkimor nuk u provua"),
            (research_job(101, steps=[{"name": monitor.RESEARCH_STEP, "status": "completed",
                                      "conclusion": "skipped", "started_at": "2026-12-15T06:30:00Z"}]),
             "nisja e hapit kërkimor nuk u provua"),
        ):
            with self.subTest(message=message):
                watch = self.inspect([primary, WEDNESDAY], {jobs_path(101): jobs})
                self.assertEqual(watch["status"], "attention")
                self.assertEqual(watch["slots"][0]["runs"], [research_loop.run_url(101)])
                self.assertIn(message, watch["research_jobs"][0]["message"])
                self.assertIn(message, monitor.weekly_markdown(self.state, watch))

    def test_missing_and_late_runs_are_reported_separately(self):
        watch = self.inspect([scheduled_run(102, "2026-12-16T09:00:00Z")])
        self.assertEqual(watch["status"], "attention")
        self.assertEqual(sum("mungon" in issue["message"] for issue in watch["findings"]), 2)
        self.assertEqual(sum("jashtë" in issue["message"] for issue in watch["findings"]), 1)

    def test_delayed_primary_cannot_be_mistaken_for_the_backup(self):
        primary = {**WEDNESDAY, "display_title": f"QuantLab research · {monitor.research_schedule.PRIMARY}"}
        watch = self.inspect([primary])
        self.assertEqual(watch["slots"][1]["runs"], [])
        self.assertEqual(watch["status"], "attention")

    def test_interruption_and_unpublished_patch_are_linked(self):
        cancelled = {**TUESDAY, "conclusion": "cancelled"}
        self.state["attempts"] = {"QL-AUTO-001": [{"workflow_run": 101, "status": "running"}]}
        watch = self.inspect([cancelled, WEDNESDAY], {
            "runs/101/artifacts?name=quantlab-recovery-101&per_page=1": {"total_count": 1},
        })
        self.assertEqual(len(watch["findings"]), 2)
        self.assertIn("cancelled", watch["findings"][0]["message"])
        self.assertIn("patch", watch["findings"][1]["message"])
        self.assertTrue(all(issue["url"].endswith("/101") for issue in watch["findings"]))

    def test_old_pending_attempt_without_patch_and_unlinked_file_are_distinct(self):
        self.state["attempts"] = {"QL-CONFIRMATION-001": [{"workflow_run": 100, "status": "running"}]}
        self.state["unlinked"] = ["QL-CONFIRMATION-001"]
        watch = self.inspect([TUESDAY, WEDNESDAY], {
            "runs/100": scheduled_run(100, "2026-12-08T06:26:00Z"),
            "runs/100/artifacts?name=quantlab-recovery-100&per_page=1": {"total_count": 0},
        })
        self.assertIn("ditari mbetet i hapur", watch["findings"][0]["message"])
        self.assertIn("mungon në ledger", watch["findings"][1]["message"])

    def test_weekly_report_contains_matched_net_returns_decision_and_evidence(self):
        evidence, reports = research_loop.review(research_loop.read(research_loop.LEDGER))
        state = monitor.published_state(evidence, reports, REVISION)
        result = next(row for row in state["results"] if row["experiment"] == "QL-AUTO-004")
        watch = self.inspect([{**TUESDAY, "id": result["run"]}, WEDNESDAY])
        report = monitor.weekly_markdown(state, watch)
        self.assertIn(f"{result['strategy']:+.2%}", report)
        self.assertIn(f"{result['buy_hold']:+.2%}", report)
        self.assertIn("+0.00%", report)
        self.assertIn(result["decision"], report)
        self.assertIn(f"/blob/{REVISION}/evidence/QL-AUTO-004.json", report)
        self.assertNotIn("QL-AUTO-001", report)

    def test_api_unavailability_creates_unknown_report_and_fails_watchdog(self):
        with TemporaryDirectory() as temporary:
            with (patch.object(monitor, "read_actions", side_effect=URLError("synthetic outage")),
                  patch("builtins.print"),
                  patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": str(Path(temporary) / "actions.md")}),
                  patch("sys.argv", ["monitor", "--output", temporary, "--revision", REVISION, "--watchdog"])):
                with self.assertRaises(SystemExit) as failure:
                    monitor.main()
            self.assertEqual(failure.exception.code, 1)
            summary = (Path(temporary) / "summary.md").read_text()
            self.assertIn("**unknown**", summary)
            self.assertNotIn("mungon një nisje", summary)
            self.assertEqual(summary, (Path(temporary) / "actions.md").read_text())

    def test_published_stress_and_confirmation_use_their_own_benchmarks(self):
        _, historical = research_loop.review(research_loop.read(research_loop.LEDGER))
        modern = {**historical["QL-AUTO-004"], "stress": {
            "strategy": {"net_return": -0.07}, "buy_hold": {"net_return": -0.03},
        }}
        confirm = {"workflow_run": 106, "paper_candidates": [], "outcomes": {
            "20": {"EmaTrend": {"net_return": -0.05}, "buy_hold": {"net_return": -0.01},
                   "cash": {"net_return": 0.0}},
        }}
        reports = {"QL-AUTO-004": modern, "QL-CONFIRMATION-001": confirm}
        evidence = {code: {"state": "verified_report", "run_url": research_loop.run_url(report["workflow_run"]),
                           "report_path": f"evidence/{code}.json"} for code, report in reports.items()}
        state = monitor.published_state(evidence, reports, REVISION)
        stress, holdout = state["results"][-2:]
        self.assertEqual((stress["scenario"], stress["strategy"], stress["buy_hold"]), ("20 bps", -0.07, -0.03))
        self.assertEqual((holdout["scenario"], holdout["decision"]), ("20 bps", "confirmation_not_qualified"))


class PublicationSnapshotTests(unittest.TestCase):
    def test_dashboard_uses_published_checkpoint_instead_of_local_head(self):
        with TemporaryDirectory() as temporary:
            path = Path(temporary)
            repo = path / "repo"
            repo.mkdir()

            def git(*args):
                return subprocess.check_output(["git", "-C", str(repo), *args], text=True).strip()

            git("init", "--initial-branch=synthetic")
            scripts = repo / "scripts"
            scripts.mkdir()
            (scripts / "monitor_research.py").write_text("from pathlib import Path\nprint(Path('state').read_text())\n")
            (repo / "state").write_text("published")
            git("add", ".")
            identity = ("-c", "user.name=Tests", "-c", "user.email=tests@example.test")
            git(*identity, "commit", "-m", "Published fixture")
            marker = path / "revision"
            marker.write_text(git("rev-parse", "HEAD"))
            (repo / "state").write_text("unpublished")
            git("add", "state")
            git(*identity, "commit", "-m", "Unpublished fixture")
            result = subprocess.run(["bash", str(ROOT / "scripts/report_published_cycle.sh"), "failure"],
                                    cwd=repo, check=True, capture_output=True, text=True,
                                    env={**os.environ, "RUNNER_TEMP": temporary,
                                         "QUANTLAB_PUBLISHED_REVISION": str(marker)})
            self.assertEqual(result.stdout.strip(), "published")
