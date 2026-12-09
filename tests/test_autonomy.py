from contextlib import chdir
from datetime import date
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from scripts import autonomous_research as autonomy, confirmation_release as release, kraken_history as history
from scripts import quant_research as engine

DATASET = Path(history.MANIFEST).read_bytes()
PLAN = Path("research/QL-CONFIRMATION-001.json").read_bytes()
IDENTITY = {"commit": "a" * 40, "workflow_run": 123, "workflow_attempt": 1, "owner": "123-1"}


class HistoryTests(unittest.TestCase):
    def test_gap_is_never_an_observed_candle(self):
        step = history.HOUR_MS
        raw = b"3600,100,100,100,100,1,1\n10800,110,110,110,110,1,1\n"
        rows, gaps = history.archive_rows(raw, step, 4 * step)
        self.assertEqual(len(gaps), 1)
        self.assertEqual(rows[1], [2 * step, 100, 100, 100, 100, 0])
        self.assertEqual(history.combine([(3 * step, 4 * step, rows[2:]), (step, 3 * step, rows[:2])],
                                        step, 4 * step), rows)
        with self.assertRaisesRegex(ValueError, "Nonconsecutive"):
            history.combine([(step, 2 * step, rows[:1]), (3 * step, 4 * step, rows[2:])], step, 4 * step)

    def test_split_reader_crosses_physical_part_boundaries(self):
        def remote(content):
            part = io.BytesIO(content)
            part.size = len(content)
            return part

        with patch.object(history.kraken, "RemoteZip", side_effect=lambda name: remote({"one": b"abc", "two": b"def"}[name])):
            with history.MultipartZip(["one", "two"]) as joined:
                joined.seek(2)
                self.assertEqual(joined.read(3), b"cde")
                joined.seek(-2, 2)
                self.assertEqual(joined.read(), b"ef")

    def test_optimizer_never_receives_a_test_window(self):
        class Market:
            def simulate(self, family, params, dates):
                self_calls.append(tuple(dates))
                return {"net_return": 0.001, "max_drawdown": 0.0}, [], {"net_return": 0.0}, [], []

        self_calls = []
        engine.select(Market(), "trend", [{"lookback": n, "threshold_bps": 50} for n in (24, 48, 72, 96)])
        self.assertEqual(self_calls.count(engine.TRAIN), 4)
        self.assertEqual(self_calls.count(engine.VALIDATION), 3)
        self.assertEqual(set(self_calls), {engine.TRAIN, engine.VALIDATION})

    def test_confirmation_dates_are_rejected_by_research_market(self):
        with self.assertRaisesRegex(ValueError, "Confirmation"):
            engine.Market([[history.timestamp("2027-01-01"), 100, 100, 100, 100, 1]])


class JournalTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.enterContext(chdir(temporary.name))
        history.MANIFEST.parent.mkdir()
        history.MANIFEST.write_bytes(DATASET)
        autonomy.write(autonomy.LEDGER, {"experiments": {}})

    def test_canceled_attempt_is_retried_without_new_experiment(self):
        first = autonomy.register(autonomy.load_state(), IDENTITY)
        duplicate = autonomy.register(autonomy.load_state(), IDENTITY)
        self.assertEqual(duplicate, first)
        other = {**IDENTITY, "workflow_attempt": 2, "owner": "123-2"}
        recovered = autonomy.register(autonomy.load_state(), other)
        self.assertEqual(recovered["registration_sha256"], first["registration_sha256"])
        self.assertEqual([x["status"] for x in recovered["attempts"]], ["interrupted", "running"])
        autonomy.register(autonomy.load_state(), {**IDENTITY, "workflow_attempt": 3, "owner": "123-3"})
        rows = autonomy.load_state()["experiments"]
        self.assertEqual(rows[0]["status"], "failed")
        self.assertEqual(len(rows[0]["attempts"]), 2)
        self.assertNotEqual(rows[0]["fingerprint"], rows[1]["fingerprint"])

    def test_duplicate_agent_grid_is_rejected(self):
        first = autonomy.register(autonomy.load_state(), IDENTITY)
        plan = autonomy.read(autonomy.registration_path(first["experiment_id"]))
        payload = {key: plan[key] for key in ("schema_version", "family", "focus", "grid", "hypothesis")}
        autonomy.write(Path("research/proposals/duplicate.json"), payload)
        proposal, source = autonomy.next_proposal(state := autonomy.load_state())
        self.assertEqual(source["kind"], "deterministic")
        self.assertTrue(any(value["status"] == "rejected" for value in state["inbox"].values()))
        self.assertNotEqual(autonomy.identity(proposal["family"], proposal["grid"]), first["fingerprint"])

    def test_invalid_archive_cannot_create_a_result(self):
        entry = autonomy.register(autonomy.load_state(), IDENTITY)
        with patch.object(history, "build", side_effect=ValueError("test archive failure")):
            result = autonomy.execute(autonomy.load_state(), IDENTITY, Path("missing"))
        self.assertEqual(result["status"], "retry")
        self.assertFalse(autonomy.result_path(entry["experiment_id"]).exists())
        self.assertEqual(autonomy.read(autonomy.LEDGER)["experiments"][entry["experiment_id"]]["failed_workflow_runs"],
                         [IDENTITY["workflow_run"]])


class PublicationTests(unittest.TestCase):
    def test_frozen_hash_and_publication_conditions(self):
        self.assertEqual(history.kraken.sha256(PLAN), release.FROZEN_HASH)
        plan = json.loads(PLAN)
        with patch.object(history.kraken, "request") as network:
            self.assertEqual(release.availability(plan, date(2027, 3, 31)), "period_incomplete")
            network.assert_not_called()
            network.side_effect = HTTPError("https://example.test", 404, "missing", {}, None)
            self.assertEqual(release.availability(plan, date(2027, 4, 1)), "waiting_for_kraken")
            network.side_effect = None
            network.return_value.__enter__.return_value.status = 200
            network.return_value.__enter__.return_value.headers = {"ETag": '"official"'}
            self.assertEqual(release.availability(plan, date(2027, 4, 1)), "available")

    def test_confirmatory_result_round_trips_into_handoff_without_repeat(self):
        from scripts import research_loop

        with TemporaryDirectory() as temporary, chdir(temporary):
            release.confirmatory.REGISTRATION.parent.mkdir()
            release.confirmatory.REGISTRATION.write_bytes(PLAN)
            plan = json.loads(PLAN)
            release.research_suite.CONFIG.parent.mkdir()
            release.research_suite.CONFIG.write_text("{}")
            autonomy.write(autonomy.LEDGER, {"experiments": {
                release.EXPERIMENT: {"registration": str(release.confirmatory.REGISTRATION),
                                     "result": None, "failed_workflow_runs": []}
            }})
            extracted = {
                "dataset_id": "fixture",
                "ohlcv_sha256": "a" * 64,
                "source_member_sha256": "b" * 64,
            }
            data = Path("cached")
            autonomy.write(data / "manifest.json", extracted)
            fixture = {"experiment_id": release.EXPERIMENT, "classification": "confirmatory",
                       "registration_sha256": release.FROZEN_HASH, "paper_candidates": []}
            with (patch.object(autonomy, "provenance", return_value=IDENTITY),
                  patch.object(release, "availability", return_value="available"),
                  patch.object(release.kraken, "build", return_value=data) as fetch,
                  patch.object(release.confirmatory, "execute", return_value=fixture)):
                self.assertEqual(release.register(), "ready")
                self.assertEqual(release.execute(Path("workspace")), "recorded")
                self.assertEqual(release.register(), "already_recorded")
                fetch.assert_called_once()
            self.assertTrue(Path(plan["dataset_manifest"]).is_file())
            evidence, reports = research_loop.review(autonomy.read(autonomy.LEDGER))
            self.assertEqual(evidence[release.EXPERIMENT]["state"], "verified_report")
            self.assertEqual(reports[release.EXPERIMENT]["commit"], IDENTITY["commit"])
