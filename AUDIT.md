# QuantLab audit · 2026-12-09

## Verified scope

| Area | Evidence and result |
| --- | --- |
| Architecture | One public repository with separate acquisition, backtesting, validation, FreqAI, handoff, dashboard and local paper-ledger entry points. The backtesting workflows have no paper-opening step. |
| Real market inputs | [Historical validation](https://github.com/titanfit102-bit/QuantLab/actions/runs/48410116758) independently reproduced 2,208 completed hourly Kraken candles and the registered Q3 hashes. An independent local download also verified 2,184 Q2 candles. |
| First backtest | [Fixed baseline](https://github.com/titanfit102-bit/QuantLab/actions/runs/48408854867) used 480 input candles, five simulated trades and verified the 0.4% per-side fee on every trade. |
| Classical research | [Exploratory suite](https://github.com/titanfit102-bit/QuantLab/actions/runs/48410116910) verified nine strategies and their fees, timestamps, capital and trade P&L. |
| Mathematical and statistical checks | [Scientific diagnostics](https://github.com/titanfit102-bit/QuantLab/actions/runs/48413049419) passed nine prefix-invariance checks and seven chronological windows. The open-price Buy and Hold liquidation matches Freqtrade's forced exit. The 42 disjoint test days returned −0.4829% for walk-forward selection, +2.9916% for matched-exposure Buy and Hold and 0% for cash under scenario costs. All Holm-adjusted comparisons failed the preregistered significance threshold. |
| AI | [FreqAI run](https://github.com/titanfit102-bit/QuantLab/actions/runs/48412015490) verified four training windows per model, correct forecast timestamps and model comparisons. All five had worse MAE than a zero-return forecast. |
| Autonomy | [Research handoff](https://github.com/titanfit102-bit/QuantLab/actions/runs/48412015185) published one proposed experiment and its evidence. Existing ChatGPT scheduling was left intact. The weekly repository health job has a read-only token and no model API. |
| Paper simulator | A real Kraken ticker response was parsed and hashed. The receipt time is local UTC. Automated fixtures verified the no-approval gate, accepted bid/ask accounting, fee treatment, quote-evidence tampering and duplicate entry/exit handling. The approvals map is empty and no virtual positions were opened. |
| Dashboard | Standalone HTML executed in headless Chromium at widths of 1,440 and 390 pixels. The chart and both tables showed the expected verified row counts, interactive failure history opened, and neither viewport had horizontal page overflow or JavaScript errors. |
| Performance and cost | The verified seven-window diagnostic took about 42 seconds from the first window launch through artifact upload. The provisioned jobs are bounded at 5–18 minutes and use public GitHub standard runners. The [health job](https://github.com/titanfit102-bit/QuantLab/actions/runs/48413049890) passed and produced an approximately 12 KB dashboard and handoff bundle. No paid service or real capital was configured. |
| Reproducibility | Registrations, public summaries, dataset and config hashes and container digests are recorded. The archive transport refuses mismatched ETags. The verifiers check dates, exact strategy names, trade fees and reconciliation. Workflow actions and container images are pinned. |

## Open findings

- Scientific promotion remains blocked pending an untouched 2027Q1 sample for the frozen strategy. A 42-day retrospective result and scenario costs provide limited evidence. Hourly candles do not reveal historical order-book conditions. The cost overlay revalues simulated fills and does not change order timing or fill selection.
- The Phase 01 dataset covers dates newer than the latest published archive. Its exact bytes are hashed and can roll out of the public OHLC endpoint. The accepted research path uses the separately pinned published quarters.
- Artifact contents expire after seven days. The durable summaries and original run links remain. Export ZIP hashes identify those exact run files. ZIP timestamps and backtest run metadata can differ across otherwise reproducible runs.
- The first cron-triggered health run is future. Push-triggered executions tested the same commands. GitHub may delay or disable schedules. No 24/7 service, authenticated exchange integration or AI API was deployed.
- Security review covered repo config, workflow permissions, token persistence, user guards, data validation and immutable dependency references. It did not establish the absence of vulnerabilities in upstream images or GitHub Actions. A complete third-party SBOM and vulnerability inventory was not independently verified.
- The public dashboard builds every health run from committed research evidence. It does not publish private ledger details or provide a continuously hosted application.
