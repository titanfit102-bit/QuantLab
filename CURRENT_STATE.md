# Current state

## Phase 01

The earlier run [48407546589](https://github.com/titanfit102-bit/QuantLab/actions/runs/48407546589)
confirmed Freqtrade 2026.10 and downloaded 480 contiguous hourly Kraken BTC/EUR candles. Its
backtest step exited with code 2 because the runner UID could not read the pinned container's
Freqtrade entry point. The inputs were independently retrieved and hashed again.

The patched workflow keeps the container's default user, mounts the inputs read-only and writes
the export to a separate directory. [Run 48408556096](https://github.com/titanfit102-bit/QuantLab/actions/runs/48408556096)
reached the Freqtrade CLI, which rejected the optional Telegram object because its required fields
were absent. The disabled Telegram and API server objects have been removed from the configuration.
A successful export and verification are pending.

Phase 02 through Phase 10 are pending. The historical baseline uses a short sample and a fixed
fee assumption. It currently uses Freqtrade's candle-based execution model without explicit spread
or slippage. See the experiment registry for parameters.
