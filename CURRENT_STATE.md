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

[Actions run 48413049419](https://github.com/titanfit102-bit/QuantLab/actions/runs/48413049419)
ran nine strategy prefix checks, seven chronological windows and three walk-forward folds
covering 42 disjoint test days. The selected rules returned −0.4829%. Matched-exposure buy-and-hold
returned +2.9916% and cash 0%. No comparison passed Holm-adjusted significance. The Q3 results
are retrospective. An untouched confirmatory sample and empirically calibrated execution model
remain pending. A [frozen confirmatory experiment](research/QL-CONFIRMATION-001.json)
awaits the 2027Q1 Kraken archive. See the [durable evidence](evidence/QL-VALIDATION-001.json).

## Phase 05 verified for retrospective research

[Actions run 48412015490](https://github.com/titanfit102-bit/QuantLab/actions/runs/48412015490)
completed 20 rolling training windows across five FreqAI models. All five produced worse forecast
MAE than a zero-return forecast. Ridge made no trades. The remaining four model strategies lost
money after the fixed fee. The strongest classical replay was +1.6634%. The
[matched report](evidence/QL-FREQAI-001.json) is retrospective.

## Phase 06 verified

[Actions run 48412015185](https://github.com/titanfit102-bit/QuantLab/actions/runs/48412015185)
generated a public research handoff with provenance, experiment failures and one bounded next
proposal. The existing ChatGPT agent can read the handoff. No second ChatGPT automation exists
from this work.

## Phase 07 implementation

The local SQLite simulator accepts public Kraken quotes and guards openings with a pinned
confirmatory result and specific user approval. The approvals list is empty. The local
quote path was tested against Kraken and the guards and accounting were tested with temporary
fixtures. No real-data virtual positions were opened.

## Phase 08 dashboard

The offline dashboard builds from committed results and is also bundled by the health workflow.
It covers model and strategy comparisons, risk, data status, technical failures and paper
eligibility. The public bundle never reads the private SQLite ledger.

## Phase 09 operations

The health workflow is configured to run weekly as well as on relevant pushes and manual
dispatch. It uses standard public runners, read-only permissions, bounded time and seven-day
artifact retention. Scheduled execution follows GitHub availability and the repository's activity.

Phase 10 findings are in [AUDIT.md](AUDIT.md).

## Phase 11 research autonomy

The combined [Kraken history](evidence/kraken-history-v1.json) covers 2021-07-01 through
2026-09-30 UTC. It contains 46,006 observed hourly candles and 26 explicit zero-volume gaps.
The research engine uses this pinned history and isolates the frozen 2027Q1 sample.
The [bounded research workflow](https://github.com/titanfit102-bit/QuantLab/actions/workflows/autonomous-research.yml)
registers attempts and keeps research evidence in Git. Agent proposals follow the
[public JSON contract](research/proposals/README.md).

[Run 48416168779](https://github.com/titanfit102-bit/QuantLab/actions/runs/48416168779) completed
and published three consecutive cycles with negative results. They are linked from the
[registry](EXPERIMENT_REGISTRY.md#phase-11-autonomous-cycles). An independent local retry test
rejected a corrupted dataset, retained its technical failure, reran the identical registration
on the real archive and returned an idempotent no-op after completion. A separate local test
ran a valid structured breakout submission through the inbox on actual archived candles.

The weekly research workflow is configured. Its initial push-triggered verification passed. A
calendar-triggered run is still pending. The 2027Q1 test and full historical eligibility review
remain gated on the official archive. No new virtual position was opened.

## v1.0

Active implementation closes with the release. Periodic research uses the existing bounded
GitHub workflow and deterministic fallback. The three historical runs retain their original
numbers after the release audit. The frozen confirmation still awaits official 2027Q1 data.
See [operating instructions](RESEARCH_PROTOCOL.md#v10-operating-instructions) and
[release audit](AUDIT.md#v10-release-audit).
