"""Reproduce the registered Kraken BTC/EUR research history with bounded range reads."""

import argparse
from bisect import bisect_right
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import datetime, timezone
import io
from itertools import accumulate
import json
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

from scripts import kraken_archive as kraken
from scripts.verify_baseline import require

HOUR_MS = 3_600_000
FIRST = "2021-07-01"
ARCHIVE_END = "2026-04-01"
QUARTERS = ("2026Q2", "2026Q3")
MANIFEST = Path("evidence/kraken-history-v1.json")
MAX_FULL_MEMBER = 12 * 1024 * 1024


def timestamp(day):
    return int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp() * 1000)


def utc(stamp):
    return datetime.fromtimestamp(stamp / 1000, timezone.utc).isoformat()


class MultipartZip(io.RawIOBase):
    """Expose the five byte-split parts as a logical seekable, standard ZIP."""

    def __init__(self, urls):
        with ThreadPoolExecutor(max_workers=5) as pool:
            self.parts = list(pool.map(kraken.RemoteZip, urls))
        self.ends = list(accumulate(part.size for part in self.parts))
        self.position = 0

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.position

    def seek(self, offset, whence=0):
        position = {0: 0, 1: self.position, 2: self.ends[-1]}[whence] + offset
        if position < 0:
            raise OSError("Negative multipart archive offset")
        self.position = position
        return position

    def read(self, size=-1):
        left = min(self.ends[-1] if size < 0 else size, self.ends[-1] - self.position)
        if left > 2 * kraken.MAX_REQUEST_BYTES:
            raise ValueError("Multipart request exceeds the byte limit")
        chunks = []
        while left > 0:
            index = bisect_right(self.ends, self.position)
            part = self.parts[index]
            offset = self.position - (self.ends[index - 1] if index else 0)
            count = min(left, part.size - offset, kraken.MAX_REQUEST_BYTES)
            part.seek(offset)
            chunks.append(part.read(count))
            self.position += count
            left -= count
        return b"".join(chunks)


def archive_rows(raw, start, end):
    selected = []
    expected = start
    gaps = []
    previous = None
    for line in csv.reader(io.StringIO(raw.decode("utf-8-sig"))):
        stamp = int(line[0]) * 1000
        require(stamp % HOUR_MS == 0 and (previous is None or stamp > previous),
                "Nonchronological source timestamps")
        previous = stamp
        if not start <= stamp < end:
            continue
        candle, = kraken.normalize((",".join(line) + "\n").encode(), stamp // 1000,
                                   stamp // 1000 + kraken.HOUR)
        require(stamp - expected <= 24 * HOUR_MS, "Source gap exceeds 24 hours")
        while expected < stamp:
            require(bool(selected), "Missing first source candle")
            last_close = selected[-1][4]
            selected.append([expected, last_close, last_close, last_close, last_close, 0.0])
            gaps.append(utc(expected))
            expected += HOUR_MS
        selected.append(candle)
        expected += HOUR_MS
    require(expected == end, "Missing final source candle")
    return selected, gaps


def combine(segments, expected_start, expected_end):
    ordered = sorted(segments, key=lambda segment: segment[0])
    rows = []
    cursor = expected_start
    for start, end, candles in ordered:
        require(start == cursor and end > start and (end - start) % HOUR_MS == 0,
                "Nonconsecutive segment bounds")
        require(len(candles) == (end - start) // HOUR_MS
                and all(row[0] == start + i * HOUR_MS for i, row in enumerate(candles)),
                "Missing, duplicate or out-of-order segment candles")
        rows.extend(candles)
        cursor = end
    require(cursor == expected_end, "Incomplete combined coverage")
    return rows


def pinned(directory, manifest):
    expected = manifest["dataset_id"]
    path = directory / expected
    raw = (path / kraken.CANDLES_FILE).read_bytes()
    require(kraken.sha256(raw) == manifest["ohlcv_sha256"], "Historical input hash mismatch")
    require(json.loads((path / "manifest.json").read_text()) == manifest, "Historical manifest mismatch")
    return json.loads(raw)


def build(directory):
    urls = [f"{kraken.BASE_URL}Kraken_OHLCVT_Full.zip.part{i:02}" for i in range(5)]
    with MultipartZip(urls) as remote, ZipFile(remote) as archive:
        candidates = [entry for entry in archive.infolist() if PurePosixPath(entry.filename).name == kraken.MEMBER]
        require(len(candidates) == 1, "Expected exactly one BTC/EUR hourly member")
        entry, = candidates
        require(0 < entry.file_size <= MAX_FULL_MEMBER, "Unexpected full archive member size")
        raw = archive.read(entry)
        sources = [{
            "kind": "multipart_zip_member",
            "member": entry.filename,
            "member_sha256": kraken.sha256(raw),
            "start_utc": utc(timestamp(FIRST)),
            "end_exclusive_utc": utc(timestamp(ARCHIVE_END)),
            "parts": [{"url": part.url, "size": part.size, "etag": part.etag} for part in remote.parts],
        }]
    first, end = timestamp(FIRST), timestamp(ARCHIVE_END)
    rows, gaps = archive_rows(raw, first, end)
    segments = [(first, end, rows)]
    for quarter in QUARTERS:
        location = kraken.build(quarter, directory / "quarters")
        source = json.loads((location / "manifest.json").read_text())
        expected = json.loads(Path(f"evidence/kraken-{quarter}.json").read_text())
        require(source == expected, f"{quarter}: source differs from registered quarter")
        start, stop = (value * 1000 for value in kraken.quarter_bounds(quarter))
        segments.append((start, stop, pinned(location.parent, source)))
        sources.append(source)
    rows = combine(segments, first, stop)
    normalized = kraken.json_bytes(rows)
    require(stop < timestamp("2027-01-01"), "Confirmation data is excluded")
    manifest = {
        "schema_version": 1,
        "pair": "BTC/EUR",
        "timeframe": "1h",
        "purpose": "historical_research_only",
        "start_utc": utc(first),
        "end_exclusive_utc": utc(stop),
        "candles": len(rows),
        "observed_candles": len(rows) - len(gaps),
        "gap_policy": "carry_previous_close_zero_volume_never_fill",
        "missing_source_hours_utc": gaps,
        "sources": sources,
        "ohlcv_sha256": kraken.sha256(normalized),
    }
    return kraken.persist(directory, manifest, normalized)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    version = build(args.output)
    print((version / "manifest.json").read_text(), end="")
