# Architecture

The baseline job obtains public Kraken OHLC through a standard-library Python downloader. It
validates complete hourly coverage and writes Freqtrade OHLCV JSON. A digest-pinned Freqtrade
container receives the configuration, baseline strategy and dataset as read-only inputs. A separate
directory receives the result ZIP. The host verifies the export and records a dataset manifest and
small public evidence bundle.

Files under `user_data/data/`, model caches and runtime results are excluded from Git. Current data
acquisition uses a limited rolling API. The historical data engine will use official Kraken
archives with provenance and versioning. The repository has no scheduler, persistent execution
service, private broker connection, AI training loop or paper ledger at this stage.
