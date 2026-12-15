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

    def test_autonomous_signals_and_regimes_are_invariant_to_future_candles(self):
        start = history.timestamp("2024-06-01")
        rows = [
            [start + i * history.HOUR_MS, price, price + 1, price - 1, price, 1]
            for i in range(750) for price in [100 + (i % 43) * 0.1]
        ]
        prefix = engine.Market(rows[:730])
        full = engine.Market(rows[:730] + [
            [row[0], row[1] * 20, row[2] * 20, row[3] * 20, row[4] * 20, row[5]]
            for row in rows[730:]
        ])
        for family in engine.FAMILIES:
            parameters = {"lookback": 24, "threshold_bps": 50}
            for previous in (721, 729):
                self.assertEqual(full.signals(family, previous, parameters),
                                 prefix.signals(family, previous, parameters))
        self.assertEqual(full.regime(730), prefix.regime(730))

    def test_gap_and_first_returning_candle_cannot_fill(self):
        start = history.timestamp("2024-06-01")
        rows = [
            [start + i * history.HOUR_MS, 100, 100, 100, 100, int(i != 750)]
            for i in range(768)
        ]
        market = engine.Market(rows)
        window = ("2024-07-02", "2024-07-03")
        with patch.object(market, "signals", side_effect=lambda family, i, params: (i in (749, 750), False)):
            result, *_ = market.simulate("trend", {}, window)
        self.assertEqual(result["trades"], 0)
        self.assertEqual(result["suppressed_gap_fills"], 2)

    def test_gap_at_window_boundary_fails_closed_for_both_benchmarks(self):
        start = history.timestamp("2024-06-01")
        window = ("2024-07-02", "2024-07-03")
        for missing in (743, 744, 766, 767):
            with self.subTest(missing=missing):
                rows = [
                    [start + i * history.HOUR_MS, 100, 100, 100, 100, int(i != missing)]
                    for i in range(768)
                ]
                with self.assertRaisesRegex(ValueError, "Boundary candle"):
                    engine.Market(rows).simulate("trend", {"lookback": 24, "threshold_bps": 50}, window)

    def test_strategy_and_buy_hold_charge_registered_costs_on_both_sides(self):
        start = history.timestamp("2024-06-01")
        rows = [[start + i * history.HOUR_MS, 100, 100, 100, 100, 1] for i in range(768)]
        market = engine.Market(rows)
        with patch.object(market, "signals", return_value=(True, False)):
            strategy, _, buy_hold, _, _ = market.simulate("trend", {}, ("2024-07-02", "2024-07-03"))
        entry_multiplier = (1 + 0.0005 + 0.0005) * (1 + 0.004)
        exit_multiplier = (1 - 0.0005 - 0.0005) * (1 - 0.004)
        expected = 0.1 * (exit_multiplier / entry_multiplier - 1)
        self.assertEqual(strategy["trades"], 1)
        self.assertAlmostEqual(strategy["net_return"], expected)
        self.assertAlmostEqual(buy_hold["net_return"], expected)

    def test_known_prior_exploration_is_flagged_on_half_open_dates(self):
        class Market:
            def simulate(self, family, params, dates):
                metrics = {"net_return": 0.0, "max_drawdown": 0.0, "trades": 0}
                return metrics, [0.0] * 28, metrics, [0.0] * 28, ["sideways"] * 28

        for window, overlap in ((("2026-04-01", "2026-07-01"), False),
                                (("2026-07-01", "2026-10-01"), True)):
            with self.subTest(window=window):
                plan = {"family": "trend", "test": window,
                        "grid": [{"lookback": 24, "threshold_bps": 50}]}
                report = engine.evaluate(plan, Market())
                self.assertEqual(report["classification"], "retrospective")
                self.assertIs(report["overlaps_prior_exploration"], overlap)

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

    def test_future_registration_ignores_external_hypotheses(self):
        first = autonomy.register(autonomy.load_state(), IDENTITY)
        plan = autonomy.read(autonomy.registration_path(first["experiment_id"]))
        payload = {key: plan[key] for key in ("schema_version", "family", "focus", "grid", "hypothesis")}
        payload["hypothesis"] = "A submitted hypothesis inferred from published test results."
        payload["grid"] = [{"lookback": 12, "threshold_bps": 240}, {"lookback": 24, "threshold_bps": 240}]
        autonomy.write(Path("research/proposals/submission.json"), payload)
        proposal, source = autonomy.generator(autonomy.load_state())
        self.assertEqual(source["kind"], "deterministic")
        self.assertNotEqual(proposal["hypothesis"], payload["hypothesis"])
        self.assertEqual(plan["methodology"], engine.methodology())
        self.assertEqual(plan["inference_budget"], 36)

    def test_hypothesis_generator_is_invariant_to_test_outcomes(self):
        state = autonomy.load_state()
        entry = autonomy.register(state, IDENTITY)
        entry["status"] = "completed"
        report_path = autonomy.result_path(entry["experiment_id"])
        validation = {"validation_regimes": {"bear": {"days": 28, "mean_daily_excess_vs_buy_hold": -0.02}},
                      "validation_choice": {"parameters": {"lookback": 24, "threshold_bps": 25}},
                      "family": entry["family"]}
        autonomy.write(report_path, {**validation, "test_metrics": {"net_return": -1}, "decision": "negative"})
        first = autonomy.generator(state)
        autonomy.write(report_path, {**validation, "test_metrics": {"net_return": 99},
                                     "stress": {"mean_daily_excess": 50}, "decision": "positive"})
        self.assertEqual(autonomy.generator(state), first)

    def test_invalid_archive_cannot_create_a_result(self):
        entry = autonomy.register(autonomy.load_state(), IDENTITY)
        with patch.object(history, "build", side_effect=ValueError("test archive failure")):
            result = autonomy.execute(autonomy.load_state(), IDENTITY, Path("missing"))
        self.assertEqual(result["status"], "retry")
        self.assertFalse(autonomy.result_path(entry["experiment_id"]).exists())
        self.assertEqual(autonomy.read(autonomy.LEDGER)["experiments"][entry["experiment_id"]]["failed_workflow_runs"],
                         [IDENTITY["workflow_run"]])

    def test_future_registration_rejects_input_hash_drift_before_fetch(self):
        state = autonomy.load_state()
        entry = autonomy.register(state, IDENTITY)
        manifest = autonomy.read(history.MANIFEST)
        autonomy.write(history.MANIFEST, {**manifest, "ohlcv_sha256": "0" * 64})
        with patch.object(history, "build") as build:
            result = autonomy.execute(state, IDENTITY, Path("missing"))
        build.assert_not_called()
        self.assertIn("input hash mismatch", result["error"])
        self.assertFalse(autonomy.result_path(entry["experiment_id"]).exists())

    def test_registered_cost_drift_fails_before_accessing_data(self):
        state = autonomy.load_state()
        entry = autonomy.register(state, IDENTITY)
        with (patch.object(engine, "FEE", 0.005),
              patch.object(history, "build") as build):
            result = autonomy.execute(state, IDENTITY, Path("missing"))
        build.assert_not_called()
        self.assertEqual(result["status"], "retry")
        self.assertIn("Registered costs differ", result["error"])
        self.assertFalse(autonomy.result_path(entry["experiment_id"]).exists())

    def test_execution_rejects_grid_that_disagrees_with_fingerprint(self):
        state = autonomy.load_state()
        entry = autonomy.register(state, IDENTITY)
        registration = autonomy.registration_path(entry["experiment_id"])
        plan = autonomy.read(registration)
        plan["grid"][0]["threshold_bps"] -= 1
        autonomy.write(registration, plan)
        entry["registration_sha256"] = autonomy.hash_file(registration)
        with patch.object(history, "build") as build:
            result = autonomy.execute(state, IDENTITY, Path("missing"))
        build.assert_not_called()
        self.assertEqual(result["status"], "retry")
        self.assertIn("Registered parameters differ", result["error"])

    def test_recovery_rejects_report_matching_changed_registration(self):
        state = autonomy.load_state()
        entry = autonomy.register(state, IDENTITY)
        code = entry["experiment_id"]
        registration = autonomy.registration_path(code)
        registration.write_bytes(registration.read_bytes() + b"\n")
        autonomy.write(autonomy.result_path(code), {
            **IDENTITY,
            "experiment_id": code,
            "registration_sha256": autonomy.hash_file(registration),
            "experiment_fingerprint": entry["fingerprint"],
        })
        with self.assertRaisesRegex(ValueError, "Saved result differs from registry"):
            autonomy.reconcile(state, entry)
        self.assertEqual(entry["status"], "running")
        self.assertIsNone(autonomy.read(autonomy.LEDGER)["experiments"][code]["result"])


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
