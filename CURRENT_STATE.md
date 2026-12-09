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

## Phase 02 verified

The historical data engine ingests official quarterly Kraken BTC/EUR archives at one-hour
resolution. A direct download verified all 2,208 candles from 2026Q3 against strict time and
OHLCVT checks. The [manifest](evidence/kraken-2026Q3.json) pins the raw CSV member and normalized
Freqtrade data by SHA-256. [Actions run 48410116758](https://github.com/titanfit102-bit/QuantLab/actions/runs/48410116758)
reproduced the registered version and passed six automated checks. A separate local Kraken
retrieval verified [2026Q2](evidence/kraken-2026Q2.json), 2,184 contiguous candles.

The importer rejects every gap, including an hour Kraken omits because no trading occurred.
It currently uses published single-file quarterly archives. The multipart full-market archive and
automatic cross-quarter stitching are outside its supported inputs. The Phase 01 window is newer
than the latest currently published archive and may age out of the live OHLC endpoint.

## Phase 03 verified

[Actions run 48410116910](https://github.com/titanfit102-bit/QuantLab/actions/runs/48410116910)
verified all nine registered strategies. [Results](evidence/QL-EXPLORATORY-001.json) cover one
exploratory period, from July 4 through September 30 UTC, with the same virtual capital and 0.4%
fee per side. The run did not model explicit spread or slippage and provides no paper candidates.

## Phase 04 retrospective diagnostics verified

[Actions run 48411085882](https://github.com/titanfit102-bit/QuantLab/actions/runs/48411085882)
ran nine strategy prefix checks, seven chronological windows and three walk-forward folds
covering 42 disjoint test days. The selected rules returned −0.4829%. Matched-exposure buy-and-hold
returned +3.0209% and cash 0%. No comparison passed Holm-adjusted significance. The Q3 results
are retrospective. An untouched confirmatory sample and empirically calibrated execution model
remain pending. See the [durable evidence](evidence/QL-VALIDATION-001.json).

Phase 05 is in its first verification run. Phases 06 through 10 are pending.
