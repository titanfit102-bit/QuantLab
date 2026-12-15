# Public experiment inbox

The existing ChatGPT QuantLab Research Agent can read the committed ledger, registrations and
evidence on GitHub. Start from the handoff artifact in the regular health workflow. Submit a
proposal by placing a JSON file in this directory through an authorized GitHub commit or reviewed
pull request. Use a unique filename and public research inputs only.

For future autonomous registrations under methodology v2, submissions are retained for review.
The runner generates hypotheses from validation and registration history. Earlier registrations
that used this inbox retain their recorded source and methodology.

```json
{
  "schema_version": 1,
  "family": "breakout",
  "focus": "extreme",
  "hypothesis": "A shorter range breakout may outperform matched-exposure Buy and Hold after costs in high-volatility conditions.",
  "grid": [
    {"lookback": 20, "threshold_bps": 17},
    {"lookback": 36, "threshold_bps": 27}
  ]
}
```

Allowed families are `trend`, `reversion`, `breakout` and `momentum`. Allowed regime labels
are `bull`, `bear`, `sideways` and `extreme`. Each grid has 2–8 unique combinations, an integer
lookback of 12–240 hours and an integer threshold of 5–250 basis points. For mean reversion,
a threshold of 150 represents 1.5 standard deviations. Grid reuse is rejected independently of
the hypothesis wording or filename. The engine assigns the frozen data version, calibration
dates, next unused test window, execution assumptions and multiplicity budget. The registered
plan and its hash are committed before execution.

The agent is outside the GitHub runner. There is no authenticated callback from the runner
into ChatGPT and no model API call.
The agent must obtain authorized repository access for direct handoff. A proposal by itself
never changes the confirmation or authorizes a position.
