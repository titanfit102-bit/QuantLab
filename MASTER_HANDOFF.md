# QuantLab handoff

The canonical repository is [titanfit102-bit/QuantLab](https://github.com/titanfit102-bit/QuantLab).
Start with [CURRENT_STATE.md](CURRENT_STATE.md), [AGENTS.md](AGENTS.md) and
[EXPERIMENT_REGISTRY.md](EXPERIMENT_REGISTRY.md). [ROADMAP.md](ROADMAP.md) lists the evidence required
to advance each phase.

Run the baseline manually in GitHub Actions while Kraken can still provide the registered window, or
inspect the recorded run and evidence. The fixed baseline is a historical engineering check. Keep its
time range, strategy and cost assumptions stable. Register a new experiment to change any of them.

The existing ChatGPT QuantLab Research Agent can exchange public experiment proposals and verified
results through the fields in [RESEARCH_PROTOCOL.md](RESEARCH_PROTOCOL.md). Integration is pending.
Cloudflare experiment 001 is outside the QuantLab repository and execution boundary.
