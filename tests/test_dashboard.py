from contextlib import chdir
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest

from scripts import autonomous_research as autonomy, build_dashboard, confirmation_release as confirmation
from scripts import kraken_history as history, research_loop


TEMPLATE = Path("dashboard/template.html").read_bytes()
STATIC_REPORTS = {
    "baseline": "QL-BASELINE-001", "exploratory": "QL-EXPLORATORY-001",
    "validation": "QL-VALIDATION-001", "ai": "QL-FREQAI-001",
}


class DashboardTests(unittest.TestCase):
    def assert_dashboard_matches_ledger(self, output):
        build_dashboard.build(output)
        html = output.read_text()
        payload = re.search(r'<script id="snapshot" type="application/json">(.*?)</script>', html)
        self.assertIsNotNone(payload)
        data = json.loads(payload[1])
        ledger = research_loop.read(research_loop.LEDGER)
        evidence = data["ledger"]["evidence"]
        self.assertEqual(set(evidence), set(ledger["experiments"]))
        expected = {}
        candidates = []
        for experiment, entry in ledger["experiments"].items():
            path = Path(entry["result"]) if entry["result"] else None
            self.assertEqual(evidence[experiment]["state"], "verified_report" if path else "pending")
            self.assertEqual(evidence[experiment]["failed_run_urls"],
                             [research_loop.run_url(run) for run in entry["failed_workflow_runs"]])
            if not path:
                continue
            report = research_loop.read(path)
            proof = research_loop.run_url(report["workflow_run"])
            self.assertEqual(evidence[experiment]["report_sha256"], research_loop.digest(path))
            self.assertEqual(evidence[experiment]["run_url"], proof)
            if experiment.startswith("QL-AUTO-"):
                expected[experiment, "Base"] = (
                    report["test_metrics"]["net_return"], report["buy_hold"]["net_return"],
                    report["cash_return"], report["decision"], proof,
                )
                if "stress" in report:
                    stress = report["stress"]
                    expected[experiment, "20 bps"] = (stress["strategy"]["net_return"],
                                                      stress["buy_hold"]["net_return"], report["cash_return"],
                                                      report["decision"], proof)
            elif experiment == confirmation.EXPERIMENT:
                candidates = report["paper_candidates"]
                plan = research_loop.read(Path(entry["registration"]))
                decision = "confirmation_qualified" if candidates else "confirmation_not_qualified"
                for slippage, metrics in report["outcomes"].items():
                    expected[experiment, f"{slippage} bps"] = (
                        metrics[plan["strategy"]]["net_return"], metrics["buy_hold"]["net_return"],
                        metrics["cash"]["net_return"], decision, proof,
                    )
        for key, experiment in STATIC_REPORTS.items():
            self.assertEqual(data[key], research_loop.read(Path(ledger["experiments"][experiment]["result"])))
        self.assertEqual(data["operations"]["confirmation"], evidence[confirmation.EXPERIMENT]["state"])
        rows = data["operations"]["results"]
        actual = {(row["experiment"], row["scenario"]): (
            row["strategy"], row["buy_hold"], row["cash"], row["decision"], row["run_url"],
        ) for row in rows}
        self.assertEqual(len(actual), len(rows), "Each experiment and cost scenario must appear once")
        self.assertEqual(actual, expected)
        self.assertEqual(data["candidates"], candidates)
        self.assertIn("state", data["next_proposal"])
        self.assertNotIn("positions", data)
        self.assertNotIn("source_response", html)
        return data

    def test_public_page_contains_real_evidence_and_no_paper_positions(self):
        with TemporaryDirectory() as temporary:
            self.assert_dashboard_matches_ledger(Path(temporary) / "index.html")

    def test_public_page_evolves_with_synthetic_results_and_confirmation(self):
        with TemporaryDirectory() as temporary, chdir(temporary):
            Path("dashboard").mkdir()
            Path("dashboard/template.html").write_bytes(TEMPLATE)
            autonomy.write(history.MANIFEST, {"dataset_id": "fixture", "ohlcv_sha256": "b" * 64})
            for quarter in (2, 3):
                autonomy.write(Path(f"evidence/kraken-2026Q{quarter}.json"), {"quarter": f"2026Q{quarter}"})
            autonomy.write(Path("research/paper_approvals.json"), {"approvals": []})
            entries = {}
            for index, code in enumerate(STATIC_REPORTS.values(), start=1):
                result = autonomy.result_path(code)
                autonomy.write(result, {"experiment_id": code, "commit": "a" * 40, "workflow_run": index})
                entries[code] = {"result": str(result), "failed_workflow_runs": []}
            frozen = confirmation.confirmatory.REGISTRATION
            autonomy.write(frozen, {"experiment_id": confirmation.EXPERIMENT, "strategy": "Synthetic"})
            entries[confirmation.EXPERIMENT] = {"registration": str(frozen), "result": None, "failed_workflow_runs": []}
            autonomy.write(research_loop.LEDGER, {"experiments": entries})

            for count in range(1, 10):
                state = autonomy.load_state()
                inputs = {"commit": "a" * 40, "workflow_run": 100 + count,
                          "workflow_attempt": 1, "owner": f"{100 + count}-1"}
                entry = autonomy.register(state, inputs)
                code = entry["experiment_id"]
                plan = research_loop.read(autonomy.registration_path(code))
                report = {
                    **inputs, "experiment_id": code, "family": entry["family"],
                    "registration_sha256": entry["registration_sha256"],
                    "experiment_fingerprint": entry["fingerprint"],
                    "validation_choice": {"parameters": plan["grid"][0]}, "validation_regimes": {},
                    "test_metrics": {"net_return": -count / 100}, "buy_hold": {"net_return": 0.02},
                    "cash_return": 0.0, "decision": "insufficient_or_negative",
                    "paper_candidates": ["Never promote a historical candidate"],
                }
                if count > 4:
                    report["stress"] = {"strategy": {"net_return": -count / 50}, "buy_hold": {"net_return": 0.01}}
                autonomy.write(autonomy.result_path(code), report)
                self.assertTrue(autonomy.reconcile(state, entry))
                if count >= 4:
                    with self.subTest(count=count):
                        data = self.assert_dashboard_matches_ledger(Path("index.html"))
                        self.assertEqual(len({row["experiment"] for row in data["operations"]["results"]}), count)
                        self.assertEqual(data["next_proposal"]["state"],
                                         "preregistration_required" if count < 9 else "historical_test_budget_exhausted")
                        self.assertEqual(data["candidates"], [])

            ledger = research_loop.read(research_loop.LEDGER)
            for candidates in ([], ["Synthetic"]):
                with self.subTest(confirmation_candidates=candidates):
                    autonomy.write(confirmation.RESULT, {
                        "experiment_id": confirmation.EXPERIMENT, "commit": "a" * 40, "workflow_run": 200,
                        "registration_sha256": research_loop.digest(frozen), "paper_candidates": candidates,
                        "outcomes": {label: {"Synthetic": {"net_return": result}, "buy_hold": {"net_return": 0.01},
                                             "cash": {"net_return": 0.0}}
                                     for label, result in (("5", 0.03), ("20", 0.02))},
                    })
                    ledger["experiments"][confirmation.EXPERIMENT]["result"] = str(confirmation.RESULT)
                    autonomy.write(research_loop.LEDGER, ledger)
                    data = self.assert_dashboard_matches_ledger(Path("index.html"))
                    self.assertEqual(data["operations"]["confirmation"], "verified_report")
                    handoff = research_loop.cycle(Path(f"handoff-{len(candidates)}"))
                    self.assertEqual(handoff["paper_candidates"], candidates)
