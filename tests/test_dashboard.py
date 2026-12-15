import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest

from scripts import build_dashboard


class DashboardTests(unittest.TestCase):
    def test_public_page_contains_real_evidence_and_no_paper_positions(self):
        with TemporaryDirectory() as temporary:
            output = Path(temporary) / "index.html"
            build_dashboard.build(output)
            html = output.read_text()
        payload = re.search(r'<script id="snapshot" type="application/json">(.*?)</script>', html)
        self.assertIsNotNone(payload)
        data = json.loads(payload[1])
        self.assertEqual(len(data["exploratory"]["strategies"]), 9)
        self.assertEqual(len(data["ai"]["models"]), 5)
        self.assertEqual(data["validation"]["nonoverlapping_test_days"], 42)
        self.assertEqual(data["baseline"]["metrics"]["total_trades"], 5)
        self.assertEqual(data["operations"]["confirmation"], "pending")
        self.assertEqual(len(data["operations"]["results"]), 4)
        self.assertIn("state", data["next_proposal"])
        self.assertNotIn("positions", data)
        self.assertNotIn("source_response", html)
