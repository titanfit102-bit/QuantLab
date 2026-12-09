import json
import stat
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts import kraken_archive as engine


class KrakenArchiveTests(unittest.TestCase):
    def setUp(self):
        self.start, _ = engine.quarter_bounds("2026Q3")
        self.end = self.start + 2 * engine.HOUR
        self.first = f"{self.start},10,12,9,11,0.2,3\n"
        self.second = f"{self.start + engine.HOUR},11,12,10,12,0.1,1\n"

    def test_normalizes_and_preserves_ohlcv_order(self):
        rows = engine.normalize((self.first + self.second).encode(), self.start, self.end)
        self.assertEqual(rows[0], [self.start * 1000, 10.0, 12.0, 9.0, 11.0, 0.2])
        self.assertEqual(len(rows), 2)

    def test_refuses_bad_coverage(self):
        for invalid in (
            self.first,
            self.first + self.first,
            self.second + self.first,
            self.first + self.second.replace(str(self.start + engine.HOUR), str(self.end)),
            self.first + self.second + self.second,
        ):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    engine.normalize(invalid.encode(), self.start, self.end)

    def test_refuses_invalid_ohlcv(self):
        for field in ("0", "nan", "-4", "inf"):
            with self.subTest(field=field):
                with self.assertRaises(ValueError):
                    invalid = self.first.replace(",0.2,", f",{field},")
                    engine.normalize((invalid + self.second).encode(), self.start, self.end)

    def test_refuses_invalid_prices_and_trade_counts(self):
        for invalid in (
            self.first.replace(",12,9,", ",10,9,"),
            self.first.replace(",12,9,", ",12,0,"),
            self.first.replace(",0.2,3", ",0.2,0"),
        ):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    engine.normalize((invalid + self.second).encode(), self.start, self.end)

    def test_refuses_current_or_future_quarter(self):
        with self.assertRaises(ValueError):
            engine.quarter_bounds("2099Q1")

    def test_version_is_idempotent_and_rejects_corruption(self):
        rows = engine.normalize((self.first + self.second).encode(), self.start, self.end)
        candles = engine.json_bytes(rows)
        manifest = {"schema_version": 1, "ohlcv_sha256": engine.sha256(candles)}
        with TemporaryDirectory() as temporary:
            output = Path(temporary)
            version = engine.persist(output, manifest, candles)
            record = json.loads((version / "manifest.json").read_bytes())
            self.assertEqual(record["dataset_id"], version.name)
            self.assertTrue(version.stat().st_mode & stat.S_IXOTH)
            self.assertEqual(engine.persist(output, manifest, candles), version)
            (version / engine.CANDLES_FILE).write_bytes(b"corrupt")
            with self.assertRaises(ValueError):
                engine.persist(output, manifest, candles)
