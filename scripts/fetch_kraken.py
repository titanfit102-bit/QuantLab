"""Download a fixed, bounded Kraken hourly OHLC dataset; fail closed."""
import datetime as dt
import hashlib
import json
from pathlib import Path
import urllib.request
import urllib.parse
import math
import pandas as pd

UTC = dt.timezone.utc
START = int(dt.datetime(2026, 11, 17, tzinfo=UTC).timestamp())
END = int(dt.datetime(2026, 12, 7, tzinfo=UTC).timestamp())

def main():
    url = "https://api.kraken.com/0/public/OHLC?" + urllib.parse.urlencode(
        {"pair": "XBTEUR", "interval": 60, "since": START - 3600}
    )
    with urllib.request.urlopen(url, timeout=30) as response:
        payload = json.load(response)
    if payload.get("error"):
        raise RuntimeError(payload["error"])
    result = payload["result"]
    keys = [k for k in result if k != "last"]
    if len(keys) != 1 or keys[0] != "XXBTZEUR":
        raise RuntimeError("Unexpected Kraken pair: " + str(keys))
    rows = []
    cutoff = min(END, int(dt.datetime.now(UTC).timestamp()) // 3600 * 3600)
    if cutoff != END:
        raise RuntimeError("Fixed experiment period not yet complete")
    for item in result[keys[0]]:
        ts = int(item[0])
        if START <= ts < END:
            o,h,l,c,v = map(float, [item[1],item[2],item[3],item[4],item[6]])
            if not all(math.isfinite(x) for x in (o,h,l,c,v)) or not (0 < l <= min(o,c) <= max(o,c) <= h and v >= 0):
                raise RuntimeError("Invalid candle")
            rows.append((ts,o,h,l,c,v))
    rows.sort()
    if [r[0] for r in rows] != list(range(START,END,3600)):
        raise RuntimeError("Incomplete, duplicate, or non-contiguous fixed data")
    df = pd.DataFrame(rows,columns=["date","open","high","low","close","volume"])
    df["date"] = pd.to_datetime(df["date"],unit="s",utc=True)
    path = Path("user_data/data/kraken/BTC_EUR-1h.feather")
    path.parent.mkdir(parents=True,exist_ok=True)
    df.to_feather(path)
    print(json.dumps({"source":"Kraken public OHLC","pair":"BTC/EUR","candles":len(rows),"start_utc":str(df.date.iloc[0]),"last_utc":str(df.date.iloc[-1]),"sha256":hashlib.sha256(path.read_bytes()).hexdigest()}))

if __name__ == "__main__":
    main()
