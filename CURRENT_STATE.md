# Current state

## Phase 01 verified

The earlier run [48407546589](https://github.com/titanfit102-bit/QuantLab/actions/runs/48407546589)
confirmed Freqtrade 2026.10 and downloaded 480 contiguous hourly Kraken BTC/EUR candles. Its
backtest step exited with code 2 because the runner UID could not read the pinned container's
Freqtrade entry point. The inputs were independently retrieved and hashed again.

The patched workflow keeps the container's default user, mounts the inputs read-only and writes
the export to a separate directory. [Run 48408556096](https://github.com/titanfit102-bit/QuantLab/actions/runs/48408556096)
reached the Freqtrade CLI, which rejected the optional Telegram object because its required fields
were absent. The disabled Telegram and API server objects have been removed from the configuration.
[Run 48408854867](https://github.com/titanfit102-bit/QuantLab/actions/runs/48408854867)
then passed on commit `be6c209034d43cc7455e66c94e883292ef10e4a8`. It exported five trades
and verified the 0.4% fee at entry and exit on each. Net P&L was −€3.16003393 (−0.3160%)
on a €1,000 virtual wallet. Maximum account drawdown was 0.9129%. The durable
[summary](evidence/QL-BASELINE-001.json) records the exact values and input hash.

## Phase 02

The historical data engine ingests official quarterly Kraken BTC/EUR archives at one-hour
resolution. A direct download verified all 2,208 candles from 2026Q3 against strict time and
OHLCVT checks. The [manifest](evidence/kraken-2026Q3.json) pins the raw CSV member and normalized
Freqtrade data by SHA-256. A dedicated Actions run verifies the same manifest from Kraken.

The importer rejects every gap, including an hour Kraken omits because no trading occurred.
It currently uses published single-file quarterly archives. The multipart full-market archive and
automatic cross-quarter stitching are outside its supported inputs. The Phase 01 window is newer
than the latest currently published archive and may age out of the live OHLC endpoint.

Phases 03 through 10 are pending. The historical baseline uses a short sample and a fixed
fee assumption. It currently uses Freqtrade's candle-based execution model without explicit spread
or slippage. See the experiment registry for parameters.
