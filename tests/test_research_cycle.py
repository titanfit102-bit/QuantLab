from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from urllib.error import URLError

from scripts import autonomous_research as autonomy, confirmation_release as confirmation
from scripts import kraken_history as history, research_cycle as cycle


ROOT = Path(__file__).resolve().parents[1]
WEEK = "2026-12-07"
OLD_WEEK = "2026-11-30"


def attempt(run, status="running", week=WEEK, day=8):
    fields = {"commit": "a" * 40, "workflow_run": run, "workflow_attempt": 1,
              "owner": f"{run}-1", "status": status}
    if week is not None:
        fields.update(schedule_week=week, scheduled_slot=f"2026-12-{day:02d}T06:43:00+00:00")
    return fields


class ResearchCycleTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(chdir(self.enterContext(TemporaryDirectory())))
        self.frozen = confirmation.confirmatory.REGISTRATION
        self.original = (ROOT / self.frozen).read_bytes()
        self.frozen.parent.mkdir()
        self.frozen.write_bytes(self.original)
        history.MANIFEST.parent.mkdir()
        history.MANIFEST.write_bytes((ROOT / history.MANIFEST).read_bytes())
        autonomy.write(autonomy.LEDGER, {"experiments": {
            confirmation.EXPERIMENT: {
                "registration": str(self.frozen), "result": None, "failed_workflow_runs": [],
            },
        }})
        self.api = Mock(side_effect=AssertionError("Unexpected GitHub request"))
        self.availability = self.enterContext(patch.object(confirmation, "availability", return_value="available"))

    def tearDown(self):
        self.assertEqual(self.frozen.read_bytes(), self.original)

    def prepare_backup(self, **kwargs):
        return cycle.prepare(attempt(22, day=9), self.api, **kwargs)

    def recovered_confirmation_report(self, prior):
        autonomy.write(confirmation.RESULT, {
            **prior, "experiment_id": confirmation.EXPERIMENT,
            "registration_sha256": confirmation.FROZEN_HASH,
        })

    def test_completed_confirmation_blocks_backup_historical_allocation(self):
        prior = attempt(21, "completed")
        autonomy.write(confirmation.STATE, {"attempts": [prior]})
        self.recovered_confirmation_report(prior)
        confirmation.reconcile()
        self.assertEqual(self.prepare_backup(), ("none", "UTC week already used"))
        self.assertEqual(autonomy.load_state()["experiments"], [])
        self.availability.assert_not_called()

    def test_legacy_completed_attempts_block_both_kinds_of_work(self):
        legacy = attempt(21, "completed", week=None)
        self.api.side_effect = None
        self.api.return_value = {"run_started_at": "2026-12-08T06:26:00Z"}
        with self.subTest(lane="historical"):
            autonomy.write(autonomy.STATE, {"experiments": [{"status": "completed", "attempts": [legacy]}]})
            self.assertEqual(self.prepare_backup(), ("none", "UTC week already used"))
        with self.subTest(lane="confirmation"):
            autonomy.write(autonomy.STATE, {"experiments": []})
            autonomy.write(confirmation.STATE, {"attempts": [legacy]})
            self.recovered_confirmation_report(legacy)
            confirmation.reconcile()
            self.assertEqual(self.prepare_backup(), ("none", "UTC week already used"))
        self.api.assert_called_with("21/attempts/1")
        self.availability.assert_not_called()

    def test_interrupted_legacy_confirmation_retries_without_new_registration(self):
        prior = attempt(21, week=None)
        autonomy.write(confirmation.STATE, {"attempts": [prior]})
        self.api.side_effect = [
            {"status": "completed", "conclusion": "cancelled"}, {"total_count": 0},
        ]
        self.assertEqual(self.prepare_backup(), ("confirmation", "ready"))
        attempts = autonomy.read(confirmation.STATE)["attempts"]
        self.assertEqual([item["status"] for item in attempts], ["interrupted", "running"])
        self.assertEqual(attempts[-1]["schedule_week"], WEEK)
        self.assertEqual(autonomy.load_state()["experiments"], [])
        self.assertEqual(self.prepare_backup(), ("none", "UTC slot already used"))

    def test_reconciles_committed_confirmation_without_archive_or_retry(self):
        prior = attempt(21, week=OLD_WEEK)
        autonomy.write(confirmation.STATE, {"attempts": [prior]})
        self.recovered_confirmation_report(prior)
        self.assertEqual(cycle.prepare(attempt(23), self.api), ("none", "Recovered committed confirmation result"))
        self.assertEqual(self.prepare_backup(), ("none", "UTC week already used"))
        self.assertEqual(autonomy.read(confirmation.STATE)["attempts"][0]["status"], "completed")
        self.availability.assert_not_called()

    def test_week_gate_allows_backup_to_confirm_if_primary_did_not_run(self):
        self.assertEqual(self.prepare_backup(), ("confirmation", "ready"))
        self.assertEqual(autonomy.load_state()["experiments"], [])
        self.assertEqual(self.prepare_backup(), ("none", "UTC slot already used"))

    def test_pending_historical_work_precedes_new_confirmation(self):
        prior = attempt(21)
        historical = autonomy.register(autonomy.load_state(), prior)
        original = autonomy.registration_path(historical["experiment_id"]).read_bytes()
        self.api.side_effect = [
            {"status": "completed", "conclusion": "cancelled"}, {"total_count": 0},
        ]
        self.assertEqual(self.prepare_backup(), ("historical", historical["experiment_id"]))
        self.assertEqual(autonomy.registration_path(historical["experiment_id"]).read_bytes(), original)
        self.availability.assert_not_called()

    def test_unpublished_outcome_blocks_retry_even_if_artifact_expired(self):
        prior = attempt(21)
        for lane in ("historical", "confirmation"):
            with self.subTest(lane=lane):
                if lane == "historical":
                    autonomy.register(autonomy.load_state(), prior)
                    journal = autonomy.STATE
                else:
                    autonomy.write(autonomy.STATE, {"experiments": []})
                    autonomy.write(confirmation.STATE, {"attempts": [prior]})
                    journal = confirmation.STATE
                original = journal.read_bytes()
                self.api.side_effect = [
                    {"status": "completed", "conclusion": "failure"},
                    {"total_count": 1, "artifacts": [{"expired": True}]},
                ]
                with self.assertRaisesRegex(RuntimeError, "Run 21 has a recovery patch"):
                    self.prepare_backup()
                self.assertEqual(journal.read_bytes(), original)
        self.availability.assert_not_called()

    def test_api_unavailability_leaves_pending_journal_unchanged(self):
        autonomy.write(confirmation.STATE, {"attempts": [attempt(21)]})
        original = confirmation.STATE.read_bytes()
        self.api.side_effect = [{"status": "completed"}, URLError("unavailable")]
        with self.assertRaises(URLError):
            self.prepare_backup()
        self.assertEqual(confirmation.STATE.read_bytes(), original)

    def test_completed_success_without_result_requires_review(self):
        autonomy.write(confirmation.STATE, {"attempts": [attempt(21)]})
        self.api.side_effect = [{"status": "completed", "conclusion": "success"}, {"total_count": 0}]
        with self.assertRaisesRegex(RuntimeError, "succeeded but its journal is still pending"):
            self.prepare_backup()
        self.availability.assert_not_called()

    def test_manual_confirmation_does_not_consume_historical_allocation(self):
        self.availability.return_value = "waiting_for_kraken"
        self.assertEqual(self.prepare_backup(confirmation_only=True),
                         ("none", "Confirmation unavailable or already recorded"))
        self.assertEqual(autonomy.load_state()["experiments"], [])
