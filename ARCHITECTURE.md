# Architecture

## Inputs and provenance

The original baseline obtains a fixed real BTC/EUR dataset from Kraken's rolling OHLC endpoint.
The historical data engine reads bounded ranges from official quarterly ZIP files. It checks a
strong ETag, ZIP integrity and hourly coverage before hashing both the source CSV member and the
normalized Freqtrade JSON. It publishes only a completed local version directory via atomic rename.
Interrupted imports can be rerun safely. Missing or invalid data fails closed.

## Research

Read-only market data, configuration and registered rules feed digest-pinned Freqtrade backtests.
The writable result directory receives the trade and statistics export. The host checks exact
coverage, wallet, stake, market, fees and reconciliation with exported trades. The scientific
diagnostic checks prefix invariance, chronological windows, comparable benchmarks and cost
scenarios. A separate digest-pinned CPU FreqAI image runs fresh model training. The verifier
checks all inference dates, prediction coverage and the number of completed training windows.

## Publication and scheduling

Verified public summaries live under `evidence/`. The agent handoff hashes the registrations and
reports, records technical outcomes and produces one proposal. The standalone HTML dashboard
builds from the same public evidence. The standard GitHub runner schedules bounded health and research jobs. The health job uses read-only permissions. Backtests run on relevant pushes or manual dispatch.

## Simulation

Local SQLite stores approved virtual fills and their original public bid/ask responses. The public
dashboard consumes candidate and approval counts from the public registry. It does not open or
read the local ledger. Backtests, forecast models and the agent exchange are isolated from the
position-opening command. The only exchange requests are public market-data calls.

## Phase 11 historical research

The combined research dataset uses bounded range reads of the officially byte-split full ZIP
and two single-file quarter releases. The extractor reads one market member, pins its SHA-256
and all part ETags, verifies source order and prices, then stitches three contiguous segments.
Missing archive rows are explicitly listed in the manifest and represented with zero-volume
carry-forward rows. The simulator suppresses fills on missing bars and immediately after them.

The autonomous journal stores public registries, bounded attempt state and result hashes in Git.
The workflow first tests the repository with a read-only token. Its publication job can create
fast-forward commits for the journal, public evidence and ledger. Scheduled and manual
confirmation share the same concurrency group. The research Python subprocesses do not receive
the publication token. The existing independent workflows remain read-only.
