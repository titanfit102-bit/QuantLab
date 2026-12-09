"""Build a versioned BTC/EUR hourly dataset from official Kraken quarter archives."""

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
from tempfile import TemporaryDirectory
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from zipfile import ZipFile

BASE_URL = "https://assets.kraken.com/marketing/institutions/"
MEMBER = "XBTEUR_60.csv"
CANDLES_FILE = "BTC_EUR-1h.json"
HOUR = 3600
MAX_REQUEST_BYTES = 2 * 1024 * 1024
MAX_MEMBER_BYTES = 512 * 1024
MAX_REQUESTS = 12


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def json_bytes(value):
    return json.dumps(value, separators=(",", ":"), sort_keys=True, allow_nan=False).encode()


def request(url, headers=None, method="GET"):
    request_headers = {"User-Agent": "QuantLab/1.0", **(headers or {})}
    for attempt in range(3):
        try:
            return urlopen(Request(url, headers=request_headers, method=method), timeout=15)
        except (URLError, TimeoutError) as error:
            if isinstance(error, HTTPError) and error.code not in {408, 429, 500, 502, 503, 504}:
                raise
            if attempt == 2:
                raise
            time.sleep(2**attempt)


class RemoteZip(io.RawIOBase):
    """Provide zipfile only the exact byte ranges it needs from a single archive version."""

    def __init__(self, url):
        self.url = url
        self.position = 0
        self.requests = 0
        with request(url, method="HEAD") as response:
            self.size = int(response.headers["Content-Length"])
            self.etag = response.headers.get("ETag", "")
        if self.size <= 0 or not self.etag.startswith('"'):
            raise ValueError("Kraken archive lacks a size or a strong ETag")

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.position

    def seek(self, offset, whence=os.SEEK_SET):
        origin = {os.SEEK_SET: 0, os.SEEK_CUR: self.position, os.SEEK_END: self.size}[whence]
        position = origin + offset
        if position < 0:
            raise OSError("Negative archive offset")
        self.position = position
        return position

    def read(self, size=-1):
        size = min(size if size >= 0 else self.size, self.size - self.position)
        if size <= 0:
            return b""
        if size > MAX_REQUEST_BYTES or self.requests >= MAX_REQUESTS:
            raise ValueError("Archive request exceeds the download budget")
        start = self.position
        end = start + size - 1
        self.requests += 1
        with request(self.url, {"Range": f"bytes={start}-{end}", "If-Match": self.etag}) as response:
            if (response.status != 206
                    or response.headers.get("ETag") != self.etag
                    or response.headers.get("Content-Range") != f"bytes {start}-{end}/{self.size}"):
                raise ValueError("Kraken returned an unexpected range or archive version")
            chunk = response.read(size + 1)
        if len(chunk) != size:
            raise ValueError("Truncated or oversized archive response")
        self.position += size
        return chunk


def quarter_bounds(quarter):
    match = re.fullmatch(r"(20[1-9][0-9])Q([1-4])", quarter)
    if not match:
        raise ValueError("Quarter must have the form YYYYQn, for example 2026Q3")
    year, number = map(int, match.groups())
    start = datetime(year, 1 + 3 * (number - 1), 1, tzinfo=timezone.utc)
    end = datetime(year + 1, 1, 1, tzinfo=timezone.utc) if number == 4 else datetime(
        year, 1 + 3 * number, 1, tzinfo=timezone.utc
    )
    if end > datetime.now(timezone.utc):
        raise ValueError("Quarter is incomplete")
    return int(start.timestamp()), int(end.timestamp())


def normalize(source, start, end):
    rows = []
    expected = start
    for line, item in enumerate(csv.reader(io.StringIO(source.decode("utf-8-sig"))), 1):
        if len(item) != 7:
            raise ValueError(f"CSV line {line}: expected seven fields")
        timestamp = int(item[0])
        if timestamp != expected or timestamp >= end:
            raise ValueError(f"CSV line {line}: expected {expected}, found {timestamp}")
        opening, high, low, close, volume = map(float, item[1:6])
        values = (opening, high, low, close, volume)
        if (not all(math.isfinite(value) for value in values)
                or not (0 < low <= min(opening, close) <= max(opening, close) <= high)
                or volume <= 0 or int(item[6]) <= 0):
            raise ValueError(f"CSV line {line}: invalid prices, volume or trade count")
        rows.append([timestamp * 1000, *values])
        expected += HOUR
    if expected != end:
        raise ValueError(f"Archive coverage ends after {len(rows)} candles, before {end}")
    return rows


def extract(archive):
    candidates = [
        entry for entry in archive.infolist()
        if PurePosixPath(entry.filename).name == MEMBER and not entry.is_dir()
    ]
    if len(candidates) != 1:
        raise ValueError(f"Expected one Kraken member named {MEMBER}")
    entry, = candidates
    if entry.file_size > MAX_MEMBER_BYTES or entry.compress_size > MAX_MEMBER_BYTES:
        raise ValueError("Kraken CSV member exceeds the extraction budget")
    return entry.filename, archive.read(entry)


def persist(root, manifest, candles):
    root.mkdir(parents=True, exist_ok=True)
    identity = sha256(json_bytes(manifest))
    target = root / identity
    record = json_bytes({**manifest, "dataset_id": identity}) + b"\n"
    if not target.exists():
        # A failed run can leave a hidden staging directory, never a partial dataset version.
        with TemporaryDirectory(prefix=".staging-", dir=root) as temporary:
            stage = Path(temporary)
            (stage / CANDLES_FILE).write_bytes(candles)
            (stage / "manifest.json").write_bytes(record)
            stage.chmod(0o755)
            try:
                stage.rename(target)
            except OSError:
                if not target.is_dir():
                    raise
    if ((target / "manifest.json").read_bytes() != record
            or sha256((target / CANDLES_FILE).read_bytes()) != manifest["ohlcv_sha256"]):
        raise ValueError(f"Existing dataset is corrupt: {target}")
    return target


def build(quarter, output):
    start, end = quarter_bounds(quarter)
    url = f"{BASE_URL}Kraken_OHLCVT_{quarter}.zip"
    with RemoteZip(url) as remote, ZipFile(remote) as archive:
        member, raw = extract(archive)
        etag = remote.etag
    rows = normalize(raw, start, end)
    candles = json_bytes(rows)
    manifest = {
        "schema_version": 1,
        "pair": "BTC/EUR",
        "timeframe": "1h",
        "quarter": quarter,
        "source_url": url,
        "source_etag": etag,
        "source_member": member,
        "source_member_sha256": sha256(raw),
        "ohlcv_sha256": sha256(candles),
        "start_utc": datetime.fromtimestamp(start, timezone.utc).isoformat(),
        "end_exclusive_utc": datetime.fromtimestamp(end, timezone.utc).isoformat(),
        "candles": len(rows),
    }
    return persist(output, manifest, candles)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("quarter", help="Published Kraken quarter, e.g. 2026Q3")
    parser.add_argument("--output", type=Path, default=Path("user_data/data/kraken/versions"))
    args = parser.parse_args()
    version = build(args.quarter, args.output)
    print((version / "manifest.json").read_text(), end="")
