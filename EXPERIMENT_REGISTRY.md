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
- Follow-up failure: [run 48408556096](https://github.com/titanfit102-bit/QuantLab/actions/runs/48408556096)
  rejected the optional Telegram object before exporting a result.
- Verified run: [48408854867](https://github.com/titanfit102-bit/QuantLab/actions/runs/48408854867).
  [Result JSON](evidence/QL-BASELINE-001.json) records five trades, one win, four losses,
  −€3.16003393 net P&L, and 0.9129% maximum account drawdown. The [result bundle](https://github.com/titanfit102-bit/QuantLab/actions/runs/48408854867/artifacts/16335199104)
  expires on 2026-12-16.
- Scientific scope: engineering baseline. Out-of-sample, benchmark, uncertainty and separate
  spread and slippage models are pending.

## QL-EXPLORATORY-001

[Preregistration and rule parameters](research/QL-EXPLORATORY-001.json). The common dataset is
the published [Kraken 2026Q3 version](evidence/kraken-2026Q3.json). This engineering experiment
compares implementation behavior over one exploratory window. Scientific qualification and
automatic promotion are outside its scope.

- [Run 48409907493](https://github.com/titanfit102-bit/QuantLab/actions/runs/48409907493) resolved
  all nine strategies but could not read candles through the container mount. The locally staged
  dataset directory had owner-only traversal permissions. No results were accepted.

- [Run 48410116910](https://github.com/titanfit102-bit/QuantLab/actions/runs/48410116910) passed.
  The [durable report](evidence/QL-EXPLORATORY-001.json) contains the result for every strategy.
  The best raw exploratory result was EmaTrend, +€6.2578668 across 11 trades. This fee-only
  result was observed on the exploratory window. The [export bundle](https://github.com/titanfit102-bit/QuantLab/actions/runs/48410116910/artifacts/16337635994)
  expires on 2026-12-16.

## QL-VALIDATION-001

[Preregistration](research/QL-VALIDATION-001.json). Three walk-forward folds hold time order with
28 training days, 14 validation days and 14 test days each. Test blocks are mutually disjoint. The
Q3 sample has already been explored, so these labels describe chronology inside a retrospective
diagnostic. They do not designate untouched confirmation data. The test revalues Freqtrade fills
under registered adverse execution scenarios, so changes in spread or slippage do not re-trigger
the original entries, stop-losses or exits. Order-book observations would be needed to calibrate
these scenario assumptions. The bootstrap inference is exploratory and limited by the short sample.

- [Run 48410735132](https://github.com/titanfit102-bit/QuantLab/actions/runs/48410735132) failed
  before the checks because the Python diagnostic's mount path shadowed Freqtrade's package.

- [Run 48410877494](https://github.com/titanfit102-bit/QuantLab/actions/runs/48410877494) passed
  all point-in-time checks. The export verifier rejected the first date range because Freqtrade
  included the 00:00 candle at the nominal exclusive end. The runner now explicitly passes the
  last eligible hourly candle.
- [Run 48411085882](https://github.com/titanfit102-bit/QuantLab/actions/runs/48411085882) passed.
  The initial calculation recorded 42 test days, −0.4829% for the selected walk-forward
  portfolio, +3.0209% for matched-exposure buy-and-hold, zero for cash, and no adjusted
  significance. The [original archive](https://github.com/titanfit102-bit/QuantLab/actions/runs/48411085882/artifacts/16338640845)
  includes all execution-cost scenarios and expires on 2026-12-16.

- [Run 48413049419](https://github.com/titanfit102-bit/QuantLab/actions/runs/48413049419) passed
  after aligning Buy and Hold with Freqtrade's forced exit at the final candle open. The
  corrected buy-and-hold result was +2.9916%. The selected walk-forward return and inference
  conclusion were unchanged. [Durable corrected report](evidence/QL-VALIDATION-001.json). [Current full artifact](https://github.com/titanfit102-bit/QuantLab/actions/runs/48413049419/artifacts/16336949650).

## QL-FREQAI-001

[Preregistration](research/QL-FREQAI-001.json). Five CPU-only regressors forecast the
three-hour return using seven point-in-time price and volume features. FreqAI generates labels
from data truncated at each training cutoff, so the final three training rows have no forward
label. Four chronological 14-day prediction windows follow 28-day rolling training windows.
The runner checks each forecast timestamp, valid prediction coverage, completed training windows
and the exported virtual trade fees. Comparison with natively simple rules uses the same market,
clipped input, evaluation period and fee. This is retrospective work without an execution stress
overlay or an untouched holdout. Models have no promotion rights.

- [Run 48411400838](https://github.com/titanfit102-bit/QuantLab/actions/runs/48411400838) passed
  the matched classical replay. FreqAI's Kraken API history check stopped model training. The
  model runner now uses the documented backtesting override only when the verified, mounted
  archive covers the full training and test periods.

- [Run 48411715665](https://github.com/titanfit102-bit/QuantLab/actions/runs/48411715665) reached
  FreqAI's startup calculation. It rejected the empty indicator-period list. The configuration
  now declares the existing longest feature period of 48 candles.

- [Run 48412015490](https://github.com/titanfit102-bit/QuantLab/actions/runs/48412015490) passed.
  All five forecasts had higher MAE than a zero-return forecast. Ridge recorded zero trades and
  the remaining four models had negative returns. The strongest classical replay was +1.6634%.
  [Durable metrics](evidence/QL-FREQAI-001.json) include forecast coverage and matched strategy
  results. The [artifact](https://github.com/titanfit102-bit/QuantLab/actions/runs/48412015490/artifacts/16339075708)
  expires on 2026-12-16.

## QL-CONFIRMATION-001

[Frozen registration](research/QL-CONFIRMATION-001.json). This forward-registered confirmation
holds parameters fixed and requires data from 2027-01-04 to 2027-04-01 UTC. The start allows
72 hours of archive data for indicator warmup. The input quarter is unpublished on 2026-12-09.
This experiment requires at least 20 closed trades, a 5% drawdown limit and evidence against
both cash and matched-exposure buy-and-hold after the registered cost stresses. Qualification
alone authorizes no paper opening.

## Phase 11 autonomous cycles

[GitHub Actions run 48416168779](https://github.com/titanfit102-bit/QuantLab/actions/runs/48416168779)
committed each preregistration before running and committed each result afterward. The cycles used
the same versioned historical data and different quarterly tests. Up to three sets of parameters
per experiment were evaluated on validation after six training trials.

| Registered hypothesis | Held-back UTC sample | Strategy return | Matched Buy and Hold | Adjusted inference |
| --- | --- | ---: | ---: | --- |
| [QL-AUTO-001 · trend](evidence/QL-AUTO-001.json) | 2024Q3 | −1.5442% | −0.3357% | Insufficient or negative |
| [QL-AUTO-002 · momentum](evidence/QL-AUTO-002.json) | 2024Q4 | −0.8058% | +5.6685% | Insufficient or negative |
| [QL-AUTO-003 · mean reversion](evidence/QL-AUTO-003.json) | 2025Q1 | −1.8984% | −1.6389% | Insufficient or negative |

Cash returned zero in all three windows. All six adjusted p-values were 1.0. All four regime
labels occurred across the experiments. Some individual quarter/regime combinations had no days
and report null rather than an invented result. The next deterministic proposal concerns a
breakout rule and has not consumed a test allocation.
