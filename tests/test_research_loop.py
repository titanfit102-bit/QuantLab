import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts import research_loop


class ResearchLoopTests(unittest.TestCase):
    def test_handoff_has_verified_provenance_and_no_candidate_promotions(self):
        with TemporaryDirectory() as temporary:
            output = Path(temporary) / "handoff"
            report = research_loop.cycle(output)
            self.assertEqual(report, json.loads((output / "agent-handoff.json").read_text()))
            expected_evidence, expected_reports = research_loop.review(research_loop.read(research_loop.LEDGER))
            self.assertEqual(report["paper_candidates"],
                             expected_reports.get("QL-CONFIRMATION-001", {}).get("paper_candidates", []))
            self.assertEqual(report["evidence"], expected_evidence)
            evidence = report["evidence"]["QL-VALIDATION-001"]
            registered = research_loop.read(Path("evidence/QL-VALIDATION-001.json"))
            self.assertTrue(evidence["run_url"].endswith(str(registered["workflow_run"])))
            self.assertEqual(len(evidence["report_sha256"]), 64)
            self.assertIn(report["next_proposal"]["state"], ("preregistration_required", "registered", "historical_test_budget_exhausted"))
