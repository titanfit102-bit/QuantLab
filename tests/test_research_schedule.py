from contextlib import chdir
from datetime import datetime
from pathlib import Path
import os
import subprocess
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch
from urllib.error import URLError
from zipfile import BadZipFile

from scripts import autonomous_research as autonomy, kraken_history as history
from scripts import research_schedule as schedule


ROOT = Path(__file__).resolve().parents[1]
PUBLISH = ROOT / "scripts/publish_research_state.sh"
PRIMARY = datetime.fromisoformat("2026-12-08T06:26:00+00:00")
BACKUP = datetime.fromisoformat("2026-12-09T06:43:00+00:00")


def scheduled_inputs(run, date=PRIMARY, cron=schedule.PRIMARY):
    return {
        "commit": "a" * 40, "workflow_run": run, "workflow_attempt": 1, "owner": f"{run}-1",
        **schedule.slot(cron, date, date),
    }


class SlotTests(unittest.TestCase):
    def test_primary_and_backup_share_a_week_in_utc(self):
        primary = schedule.slot(schedule.PRIMARY, PRIMARY, PRIMARY)
        backup = schedule.slot(schedule.BACKUP, BACKUP, BACKUP)
        self.assertEqual(primary["schedule_week"], backup["schedule_week"])
        self.assertNotEqual(primary["scheduled_slot"], backup["scheduled_slot"])

    def test_early_late_stale_and_unrecognized_events_are_ignored(self):
        for cron, created, now in (
            (schedule.PRIMARY, PRIMARY.replace(minute=25), PRIMARY),
            (schedule.PRIMARY, PRIMARY, PRIMARY.replace(hour=8)),
            (schedule.BACKUP, PRIMARY, BACKUP),
            (schedule.PRIMARY, PRIMARY, PRIMARY.replace(day=15)),
            (schedule.PRIMARY, BACKUP, BACKUP),
            ("unexpected", PRIMARY, PRIMARY),
        ):
            with self.subTest(cron=cron, created=created, now=now):
                self.assertIsNone(schedule.slot(cron, created, now))


class ScheduledJournalTests(unittest.TestCase):
    def setUp(self):
        manifest = (ROOT / history.MANIFEST).read_bytes()
        temporary = self.enterContext(TemporaryDirectory())
        self.enterContext(chdir(temporary))
        history.MANIFEST.parent.mkdir()
        history.MANIFEST.write_bytes(manifest)
        autonomy.write(autonomy.LEDGER, {"experiments": {}})

    def test_backup_can_register_when_primary_did_not_run(self):
        entry = autonomy.register(autonomy.load_state(), scheduled_inputs(21, BACKUP, schedule.BACKUP))
        self.assertEqual(entry["experiment_id"], "QL-AUTO-001")
        self.assertEqual(entry["registration_week"], "2026-12-07")

    def test_duplicate_slot_and_third_attempt_are_rejected(self):
        primary = scheduled_inputs(21)
        entry = autonomy.register(autonomy.load_state(), primary)
        code = entry["experiment_id"]
        path = autonomy.registration_path(code)
        original = path.read_bytes()
        self.assertIsNone(autonomy.register(autonomy.load_state(), scheduled_inputs(22)))
        backup = scheduled_inputs(23, BACKUP, schedule.BACKUP)
        recovered = autonomy.register(autonomy.load_state(), backup)
        self.assertEqual(recovered["experiment_id"], code)
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual([x["status"] for x in recovered["attempts"]], ["interrupted", "running"])
        self.assertIsNone(autonomy.register(autonomy.load_state(), scheduled_inputs(24, BACKUP, schedule.BACKUP)))
        next_primary = PRIMARY.replace(day=15)
        self.assertIsNone(autonomy.register(autonomy.load_state(), scheduled_inputs(25, next_primary)))
        persisted = autonomy.load_state()["experiments"]
        self.assertEqual(len(persisted), 1)
        self.assertEqual(persisted[0]["status"], "failed")
        ledger = autonomy.read(autonomy.LEDGER)
        self.assertEqual(ledger["experiments"][code]["failed_workflow_runs"], [21, 23])

    def test_saved_result_is_recovered_without_execution_or_new_registration(self):
        primary = scheduled_inputs(21)
        entry = autonomy.register(autonomy.load_state(), primary)
        code = entry["experiment_id"]
        path = autonomy.result_path(code)
        autonomy.write(path, {
            **primary, "experiment_id": code, "registration_sha256": entry["registration_sha256"],
            "experiment_fingerprint": entry["fingerprint"], "validation_regimes": {}, "family": entry["family"],
        })
        original = path.read_bytes()
        backup = scheduled_inputs(22, BACKUP, schedule.BACKUP)
        self.assertIsNone(autonomy.register(autonomy.load_state(), backup))
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(autonomy.load_state()["experiments"][0]["status"], "completed")
        ledger = autonomy.read(autonomy.LEDGER)
        self.assertEqual(ledger["experiments"][code]["result"], str(path))
        self.assertIsNone(autonomy.register(autonomy.load_state(), backup))
        next_week = autonomy.register(autonomy.load_state(), scheduled_inputs(23, PRIMARY.replace(day=15)))
        self.assertEqual(next_week["experiment_id"], "QL-AUTO-002")

    def test_download_errors_are_durable_and_retry_is_bounded(self):
        primary = scheduled_inputs(21)
        entry = autonomy.register(autonomy.load_state(), primary)
        code = entry["experiment_id"]
        for inputs, error, expected in (
            (primary, URLError("synthetic network outage"), "retry"),
            (scheduled_inputs(22, BACKUP, schedule.BACKUP), BadZipFile("synthetic corruption"), "failed"),
        ):
            if expected == "failed":
                autonomy.register(autonomy.load_state(), inputs)
            with patch.object(history, "build", side_effect=error):
                output = autonomy.execute(autonomy.load_state(), inputs, Path("scratch"))
            self.assertEqual(output["status"], expected)
            self.assertIn(type(error).__name__, output["error"])
            self.assertFalse(autonomy.result_path(code).exists())
        self.assertEqual(autonomy.read(autonomy.LEDGER)["experiments"][code]["failed_workflow_runs"], [21, 22])

    def test_execution_timeout_is_recorded_before_runner_timeout(self):
        primary = scheduled_inputs(21)
        autonomy.register(autonomy.load_state(), primary)
        with patch.object(history, "build", side_effect=lambda _: time.sleep(5)):
            output = autonomy.execute(autonomy.load_state(), primary, Path("scratch"), timeout=1)
        self.assertEqual(output["status"], "retry")
        self.assertIn("ExecutionDeadlineExceeded", output["error"])

    def test_hash_mismatch_is_retried_with_verified_synthetic_candles(self):
        manifest = {"ohlcv_sha256": history.kraken.sha256(b"[[0,100,100,100,100,1]]")}
        dataset = history.kraken.persist(Path("data"), manifest, b"[[0,100,100,100,100,1]]")
        history.MANIFEST.write_bytes((dataset / "manifest.json").read_bytes())
        candle_file = dataset / history.kraken.CANDLES_FILE
        candles = candle_file.read_bytes()
        candle_file.write_bytes(candles + b"\n")
        primary = scheduled_inputs(21)
        entry = autonomy.register(autonomy.load_state(), primary)
        code = entry["experiment_id"]
        with patch.object(autonomy.engine, "evaluate") as evaluate:
            output = autonomy.execute(autonomy.load_state(), primary, Path("data"))
        evaluate.assert_not_called()
        self.assertIn("Historical input hash mismatch", output["error"])

        candle_file.write_bytes(candles)
        backup = scheduled_inputs(22, BACKUP, schedule.BACKUP)
        autonomy.register(autonomy.load_state(), backup)
        synthetic = {"decision": "fixture", "test_metrics": {}, "buy_hold": {}}
        with (patch.object(autonomy.engine, "Market", side_effect=lambda rows: rows),
              patch.object(autonomy.engine, "evaluate", return_value=synthetic) as evaluate,
              patch.object(autonomy.subprocess, "check_output", return_value="b" * 40)):
            self.assertEqual(autonomy.execute(autonomy.load_state(), backup, Path("data"))["decision"], "fixture")
        self.assertEqual(evaluate.call_args.args[1], [[0, 100, 100, 100, 100, 1]])
        self.assertTrue(autonomy.result_path(code).exists())
        self.assertEqual(autonomy.load_state()["experiments"][0]["status"], "completed")
        ledger = autonomy.read(autonomy.LEDGER)["experiments"][code]
        self.assertEqual(ledger["result"], str(autonomy.result_path(code)))
        self.assertEqual(ledger["failed_workflow_runs"], [21])


class PublicationTests(unittest.TestCase):
    def setUp(self):
        temporary = Path(self.enterContext(TemporaryDirectory()))
        self.remote = temporary / "remote.git"
        self.checkout = temporary / "checkout"
        self.target = "refs/heads/synthetic"
        self.recovery = temporary / "recovery.patch"
        self.git(temporary, "init", "--bare", str(self.remote))
        self.git(temporary, "init", "--initial-branch=synthetic", str(self.checkout))
        self.git(self.checkout, "remote", "add", "origin", str(self.remote))
        self.git(self.checkout, "-c", "user.name=Tests", "-c", "user.email=tests@example.test",
                 "commit", "--allow-empty", "-m", "Synthetic base")
        self.git(self.checkout, "push", "origin", self.target)
        self.base = self.git(self.checkout, "rev-parse", "HEAD")
        for directory in ("research/autonomy", "evidence"):
            (self.checkout / directory).mkdir(parents=True)
        (self.checkout / "research/ledger.json").write_text("{}")
        (self.checkout / "evidence/synthetic.json").write_text('{"synthetic": true}')

    def git(self, directory, *args):
        return subprocess.run(["git", *args], cwd=directory, text=True, capture_output=True,
                              check=True).stdout.strip()

    def publish(self):
        return subprocess.run(
            ["bash", str(PUBLISH), "Record synthetic result", self.target], cwd=self.checkout,
            env={**os.environ, "QUANTLAB_PUBLISH_TOKEN": "fixture",
                 "QUANTLAB_RECOVERY_PATCH": str(self.recovery)},
            text=True, capture_output=True, timeout=30,
        )

    def test_successful_push_and_exact_patch(self):
        result = self.publish()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.git(self.remote, "show", f"{self.target}:evidence/synthetic.json"),
                         '{"synthetic": true}')
        self.assertIn("Record synthetic result", self.recovery.read_text())

    def test_permission_denied_preserves_patch(self):
        hook = self.remote / "hooks/pre-receive"
        hook.write_text("#!/bin/sh\necho 'permission denied' >&2\nexit 1\n")
        hook.chmod(0o755)
        result = self.publish()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("permission denied", result.stderr)
        self.assertEqual(self.git(self.remote, "rev-parse", self.target), self.base)
        self.assertIn("synthetic.json", self.recovery.read_text())

    def test_transient_push_failure_retries_without_second_commit(self):
        hook = self.remote / "hooks/pre-receive"
        hook.write_text("#!/bin/sh\nif [ ! -f attempted ]; then touch attempted; exit 1; fi\n")
        hook.chmod(0o755)
        result = self.publish()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.git(self.remote, "rev-list", "--count", f"{self.base}..{self.target}"), "1")

    def test_non_fast_forward_leaves_competing_commit_intact(self):
        self.git(self.checkout, "-c", "user.name=Tests", "-c", "user.email=tests@example.test",
                 "commit", "--allow-empty", "-m", "Competing commit")
        self.git(self.checkout, "push", "origin", self.target)
        competing = self.git(self.checkout, "rev-parse", "HEAD")
        self.git(self.checkout, "update-ref", "HEAD", self.base)
        result = self.publish()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Publication conflict", result.stderr)
        self.assertEqual(self.git(self.remote, "rev-parse", self.target), competing)
        self.assertIn("synthetic.json", self.recovery.read_text())
