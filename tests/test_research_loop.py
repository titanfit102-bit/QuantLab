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
            self.assertEqual(report["paper_candidates"], [])
            evidence = report["evidence"]["QL-VALIDATION-001"]
            registered = research_loop.read(Path("evidence/QL-VALIDATION-001.json"))
            self.assertTrue(evidence["run_url"].endswith(str(registered["workflow_run"])))
            self.assertEqual(len(evidence["report_sha256"]), 64)
            self.assertEqual(report["next_proposal"]["state"], "awaiting_untouched_data")

    def test_missing_diagnostics_prioritizes_reproduction(self):
        self.assertEqual(research_loop.propose({})["experiment_to_review"], "QL-VALIDATION-001")
