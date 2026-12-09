# QuantLab handoff

The canonical repository is [titanfit102-bit/QuantLab](https://github.com/titanfit102-bit/QuantLab).
Start with [CURRENT_STATE.md](CURRENT_STATE.md), [AGENTS.md](AGENTS.md),
[EXPERIMENT_REGISTRY.md](EXPERIMENT_REGISTRY.md) and [AUDIT.md](AUDIT.md).
The [ROADMAP.md](ROADMAP.md) records accepted scope and open items.

Published evidence covers the first Kraken baseline, two dataset quarters, nine fixed classical
strategies, bias and cost diagnostics, and five FreqAI CPU models. The public dashboard and agent
handoff are downloadable from [health runs](https://github.com/titanfit102-bit/QuantLab/actions/workflows/operations.yml).
Use local unit tests before publishing changes. Match each report to its specific workflow, commit,
registration hash and dataset version.

The next untouched sample is the frozen [2027Q1 EmaTrend experiment](research/QL-CONFIRMATION-001.json).
The official archive manifest must be registered before running the confirmation. The weekly health
workflow reports readiness. The public ChatGPT QuantLab Research Agent can consume the handoff
format in [RESEARCH_PROTOCOL.md](RESEARCH_PROTOCOL.md). Paper positions require separate explicit
approval even if a candidate passes. Cloudflare experiment 001 is outside this repository.

Phase 11 verification used [run 48416168779](https://github.com/titanfit102-bit/QuantLab/actions/runs/48416168779)
and the [public research register](research/ledger.json). The recurring runner picks at most one
registered attempt. Before stepping in, inspect `research/autonomy/state.json` for retries
and the linked provenance. Use the [proposal inbox](research/proposals/README.md) to submit
new hypotheses. The currently registered holdout remains immutable and the runner checks for
publication only after 2027-04-01 UTC.
