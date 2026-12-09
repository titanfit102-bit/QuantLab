"""Simulate approved BTC/EUR fills locally using public Kraken quotes."""

import argparse
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sqlite3
from urllib.request import Request, urlopen

QUOTE_URL = "https://api.kraken.com/0/public/Ticker?pair=XBTEUR"
APPROVALS = Path("research/paper_approvals.json")
DEFAULT_LEDGER = Path("user_data/paper-ledger.sqlite3")
MAX_VIRTUAL_STAKE = Decimal("100")
SCHEMA = """
CREATE TABLE IF NOT EXISTS positions (
    approval_id TEXT PRIMARY KEY,
    strategy TEXT NOT NULL,
    approval_reference TEXT NOT NULL,
    stake_eur TEXT NOT NULL,
    quantity_btc TEXT NOT NULL,
    fee_rate TEXT NOT NULL,
    entry_fee_eur TEXT NOT NULL,
    entry_reason TEXT NOT NULL,
    entered_utc TEXT NOT NULL,
    entry_price_eur TEXT NOT NULL,
    entry_quote_json TEXT NOT NULL,
    closed_utc TEXT,
    exit_price_eur TEXT,
    exit_fee_eur TEXT,
    exit_reason TEXT,
    exit_quote_json TEXT,
    pnl_eur TEXT
)
"""


def utc_now():
    return datetime.now(timezone.utc)


def positive_price(value):
    price = Decimal(value)
    if not price.is_finite() or price <= 0:
        raise ValueError("Invalid Kraken quote price")
    return price


def parse_quote(raw, received):
    payload = json.loads(raw)
    if payload["error"] or set(payload["result"]) != {"XXBTZEUR"}:
        raise ValueError("Unexpected Kraken quote response")
    ticker = payload["result"]["XXBTZEUR"]
    ask, bid = positive_price(ticker["a"][0]), positive_price(ticker["b"][0])
    if bid > ask:
        raise ValueError("Kraken returned a crossed quote")
    return {
        "pair": "BTC/EUR",
        "source": QUOTE_URL,
        "received_utc": received.isoformat(),
        "bid": str(bid),
        "ask": str(ask),
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "source_response": raw.decode(),
    }


def market_quote():
    request = Request(QUOTE_URL, headers={"User-Agent": "QuantLab/1.0", "Cache-Control": "no-cache"})
    with urlopen(request, timeout=10) as response:
        raw = response.read(64 * 1024 + 1)
    if len(raw) > 64 * 1024:
        raise ValueError("Kraken quote exceeded the response limit")
    return parse_quote(raw, utc_now())


def verified_approval(approval_id):
    approvals = json.loads(APPROVALS.read_text())["approvals"]
    if approval_id not in approvals:
        raise ValueError("This virtual opening has no approved candidate or user authorization")
    authorization = approvals[approval_id]
    evidence = Path(authorization["evidence"]).resolve()
    if not evidence.is_relative_to(Path("evidence").resolve()):
        raise ValueError("Candidate evidence must be part of the repository evidence")
    raw = evidence.read_bytes()
    if hashlib.sha256(raw).hexdigest() != authorization["evidence_sha256"]:
        raise ValueError("Candidate evidence changed")
    result = json.loads(raw)
    if (result["classification"] != "confirmatory"
            or authorization["strategy"] not in result["paper_candidates"]
            or authorization["pair"] != "BTC/EUR"
            or not authorization["user_approval_reference"].strip()):
        raise ValueError("Missing scientific qualification or explicit user approval")
    expiry = datetime.fromisoformat(authorization["expires_utc"])
    if expiry <= utc_now():
        raise ValueError("Virtual opening authorization has expired")
    stake = Decimal(authorization["stake_eur"])
    fee = Decimal(authorization["fee_per_side"])
    if not (stake.is_finite() and 0 < stake <= MAX_VIRTUAL_STAKE and fee.is_finite() and 0 <= fee <= Decimal("0.01")):
        raise ValueError("Invalid virtual stake or fee")
    return authorization


def validate_quote(quote):
    if quote["pair"] != "BTC/EUR" or quote["source"] != QUOTE_URL:
        raise ValueError("Unexpected quote market")
    received = datetime.fromisoformat(quote["received_utc"])
    if not 0 <= (utc_now() - received).total_seconds() <= 30:
        raise ValueError("Stale local quote receipt")
    raw = quote["source_response"].encode()
    if parse_quote(raw, received) != quote:
        raise ValueError("Quote differs from its source evidence")


def reason_text(reason):
    if not 1 <= len(reason.strip()) <= 500:
        raise ValueError("Provide a concise simulation decision reason")
    return reason.strip()


def record_open(path, approval_id, reason, quote=None):
    authorization = verified_approval(approval_id)
    reason = reason_text(reason)
    quote = quote if quote is not None else market_quote()
    validate_quote(quote)
    if datetime.fromisoformat(quote["received_utc"]) >= datetime.fromisoformat(authorization["expires_utc"]):
        raise ValueError("Virtual opening authorization expired before the quote")
    price = positive_price(quote["ask"])
    stake = Decimal(authorization["stake_eur"])
    fee = Decimal(authorization["fee_per_side"])
    quantity = stake / (price * (1 + fee))
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path, timeout=10) as db:
        db.execute(SCHEMA)
        db.execute("""
            INSERT INTO positions (
                approval_id, strategy, approval_reference, stake_eur, quantity_btc, fee_rate,
                entry_fee_eur, entry_reason, entered_utc, entry_price_eur, entry_quote_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            approval_id, authorization["strategy"], authorization["user_approval_reference"],
            str(stake), str(quantity), str(fee), str(quantity * price * fee), reason,
            quote["received_utc"], str(price), json.dumps(quote),
        ))


def record_close(path, approval_id, quote, reason):
    validate_quote(quote)
    with sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True, timeout=10) as db:
        row = db.execute(
            "SELECT stake_eur, quantity_btc, fee_rate, entered_utc FROM positions "
            "WHERE approval_id = ? AND closed_utc IS NULL", (approval_id,),
        ).fetchone()
        if row is None:
            raise ValueError("No matching virtual position is open")
        stake, quantity, fee = map(Decimal, row[:3])
        if datetime.fromisoformat(quote["received_utc"]) < datetime.fromisoformat(row[3]):
            raise ValueError("Exit quote predates entry")
        bid = positive_price(quote["bid"])
        gross = quantity * bid
        exit_fee = gross * fee
        pnl = gross - exit_fee - stake
        changed = db.execute("""
            UPDATE positions
            SET closed_utc = ?, exit_price_eur = ?, exit_fee_eur = ?, exit_reason = ?,
                exit_quote_json = ?, pnl_eur = ?
            WHERE approval_id = ? AND closed_utc IS NULL
        """, (
            quote["received_utc"], str(bid), str(exit_fee), reason_text(reason),
            json.dumps(quote), str(pnl), approval_id,
        )).rowcount
        if changed != 1:
            raise ValueError("Virtual position was closed concurrently")


def status(path):
    if not path.exists():
        return {"ledger_exists": False, "positions": []}
    with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=10) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute("""
            SELECT approval_id, strategy, stake_eur, entered_utc, entry_price_eur,
                   entry_fee_eur, entry_reason, closed_utc, exit_price_eur, exit_fee_eur,
                   exit_reason, pnl_eur
            FROM positions ORDER BY entered_utc, approval_id
        """)
        return {"ledger_exists": True, "positions": [dict(row) for row in rows]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", type=Path, default=DEFAULT_LEDGER)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status")
    commands.add_parser("quote")
    for command in ("open", "close"):
        position = commands.add_parser(command)
        position.add_argument("approval_id")
        position.add_argument("--reason", required=True)
    args = parser.parse_args()
    if args.command == "quote":
        result = market_quote()
    else:
        if args.command == "open":
            record_open(args.ledger, args.approval_id, args.reason)
        elif args.command == "close":
            record_close(args.ledger, args.approval_id, market_quote(), args.reason)
        result = status(args.ledger)
    print(json.dumps(result, indent=2))
