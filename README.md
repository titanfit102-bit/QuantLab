# QuantLab

Independent quantitative research laboratory. Paper research only. No live trading, exchange credentials, leverage, paid services or changes to Cloudflare experiment 001. Public repository contains only public research baselines and infrastructure; proprietary strategies and confidential results must stay elsewhere.

## Phase 1
A bounded Freqtrade backtest on Kraken BTC/EUR spot, using a fixed illustrative fee of 0.4% per side. The initial moving-average strategy is a public engineering baseline, not a trading recommendation. Results are provisional, not evidence of profitability. No automatic promotion to live trading.

## Reproducibility
Use a pinned Freqtrade release, fixed UTC dates, completed candles, explicit fees, data coverage checks and no cached backtest results. Report data hashes, versions and actual metrics. Missing or invalid data must fail closed. Never fabricate results.

## Cost and security
Standard hosted Linux runner on public GitHub only. Bounded jobs, no paid runner, no external AI API, no API credentials, read-only workflow token. No untrusted PR execution. Do not publish proprietary strategies or personal information. Check account quotas and terms separately; no absolute guarantee of free usage.

## Status
See Actions for actual execution status. Initial phase is a technical smoke test; FreqAI, out-of-sample validation, benchmark comparisons and autonomous research integration are subsequent gates.
