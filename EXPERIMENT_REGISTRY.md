# Experiment registry

## QL-BASELINE-001

Engineering hypothesis: Freqtrade can load a fixed real Kraken spot dataset, run the pre-existing
public moving-average strategy and export a result with an auditable fee and date range.

- Market: Kraken BTC/EUR spot, 1-hour completed candles.
- Dataset UTC: 2026-11-17 00:00 inclusive through 2026-12-07 00:00 exclusive.
- Evaluation UTC: 2026-11-20 00:00 through the final candle at 2026-12-06 23:00 inclusive.
- Dataset SHA-256: `ed53981fe8a0a9053f018f1362c92480192d40d187fa7ae519bf58b9fcc95c3f`.
- Strategy: 12/48-hour simple moving-average cross, 48 warmup candles, 6% ROI target,
  3% stop-loss, long-only, at most one position.
- Capital: €1,000 virtual wallet, €100 virtual stake, 0.4% simulated fee per side.
- Acceptance: one verified export with the registered window, fixed data hash and consistent P&L.
- Failure: [run 48407546589](https://github.com/titanfit102-bit/QuantLab/actions/runs/48407546589)
  stopped at container startup. No backtest result.
- Scientific scope: engineering baseline. Out-of-sample, benchmark, uncertainty and separate
  spread and slippage models are pending.
