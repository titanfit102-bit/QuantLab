# QuantLab

Independent quantitative research laboratory. Paper research only. No live trading, exchange credentials, leverage, paid services or changes to Cloudflare experiment 001. Public repository contains only public research baselines and infrastructure; proprietary strategies and confidential results must stay elsewhere.

## Phase 1
A bounded Freqtrade backtest on Kraken BTC/EUR spot, using a fixed illustrative fee of 0.4% per side. The initial moving-average strategy is a public engineering baseline, not a trading recommendation. Results are provisional, not evidence of profitability. No automatic promotion to live trading.

## Reproducibility
Use a pinned Freqtrade release, fixed UTC dates, completed candles, explicit fees, data coverage checks and no cached backtest results. Report data hashes, versions and actual metrics. Missing or invalid data must fail closed. Never fabricate results.

## Cost and security
Standard hosted Linux runner on public GitHub only. Bounded jobs, no paid runner, no external AI API, no API credentials, read-only workflow token. No untrusted PR execution. Do not publish proprietary strategies or personal information. Check account quotas and terms separately; no absolute guarantee of free usage.

## Status

The first verified Freqtrade baseline used real BTC/EUR candles and ended at −€3.16 with five
simulated trades. See the [experiment registry](EXPERIMENT_REGISTRY.md) and
[verified summary](evidence/QL-BASELINE-001.json).

Build a versioned historical dataset from Kraken's official quarterly archive with Python 3.12:

```bash
python scripts/kraken_archive.py 2026Q3
python -m unittest discover -s tests -v
```

The command writes a SHA-addressed directory under `user_data/data/kraken/versions/`.
The registered [2026Q3 manifest](evidence/kraken-2026Q3.json) describes the data from July through
September. See [CURRENT_STATE.md](CURRENT_STATE.md) for phase status and limitations.

## Dashboard and local simulator

Generate the standalone dashboard from the repository's verified public evidence.

```bash
python -m scripts.build_dashboard --output /tmp/quantlab/index.html
python -m scripts.paper_ledger status
```

Open the HTML locally, or download the dashboard and agent handoff from the
[health workflow](https://github.com/titanfit102-bit/QuantLab/actions/workflows/operations.yml).
The weekly health job builds both files, checks public quote access and runs the unit suite.
It does not replay the expensive backtests or activate simulated positions.
