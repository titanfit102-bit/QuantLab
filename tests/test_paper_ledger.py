from datetime import timedelta
from decimal import Decimal
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import paper_ledger as ledger


def quote(bid, ask):
    payload = {"error": [], "result": {"XXBTZEUR": {"a": [ask], "b": [bid]}}}
    return ledger.parse_quote(json.dumps(payload).encode(), ledger.utc_now())


class PaperLedgerTests(unittest.TestCase):
    def test_unapproved_open_never_fetches_quote_or_creates_ledger(self):
        with TemporaryDirectory() as temporary, patch.object(ledger, "market_quote") as market:
            path = Path(temporary) / "virtual.sqlite3"
            with self.assertRaisesRegex(ValueError, "no approved candidate"):
                ledger.record_open(path, "missing", "Synthetic guard test")
            market.assert_not_called()
            self.assertFalse(path.exists())

    def test_quote_rejects_spread_or_evidence_corruption(self):
        with self.assertRaises(ValueError):
            quote("100", "99")
        sample = quote("100", "101")
        sample["bid"] = "102"
        with self.assertRaises(ValueError):
            ledger.validate_quote(sample)

    def test_virtual_accounting_and_duplicate_actions(self):
        approval = {
            "strategy": "UnitTestFixture",
            "user_approval_reference": "Synthetic fixture",
            "stake_eur": "100",
            "fee_per_side": "0.004",
            "expires_utc": (ledger.utc_now() + timedelta(hours=1)).isoformat(),
        }
        with TemporaryDirectory() as temporary, patch.object(ledger, "verified_approval", return_value=approval):
            path = Path(temporary) / "virtual.sqlite3"
            self.assertFalse(ledger.status(path)["ledger_exists"])
            ledger.record_open(path, "fixture", "Synthetic entry", quote("99", "100"))
            with self.assertRaises(sqlite3.IntegrityError):
                ledger.record_open(path, "fixture", "Synthetic duplicate entry", quote("99", "100"))
            ledger.record_close(path, "fixture", quote("110", "111"), "Synthetic exit")
            row, = ledger.status(path)["positions"]
            expected = Decimal("100") / Decimal("100.4") * Decimal("110") * Decimal("0.996") - 100
            self.assertAlmostEqual(Decimal(row["pnl_eur"]), expected)
            self.assertEqual(row["entry_price_eur"], "100")
            self.assertEqual(row["exit_price_eur"], "110")
            with self.assertRaises(ValueError):
                ledger.record_close(path, "fixture", quote("110", "111"), "Synthetic duplicate exit")
