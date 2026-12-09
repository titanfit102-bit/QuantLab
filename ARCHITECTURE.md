# Architecture

The baseline job obtains public Kraken OHLC through a standard-library Python downloader. It
validates complete hourly coverage and writes Freqtrade OHLCV JSON. A digest-pinned Freqtrade
container receives the configuration, baseline strategy and dataset as read-only inputs. A separate
directory receives the result ZIP. The host verifies the export and records a dataset manifest and
small public evidence bundle.

Files under `user_data/data/`, model caches and runtime results are excluded from Git. Current data
acquisition for the original baseline uses a limited rolling API. The historical data engine reads
bounded ranges from official quarterly ZIP files, with version consistency checked against a
strong ETag. ZIP integrity and hourly coverage are checked before hashing the source member and
canonical Freqtrade JSON. It publishes only a completed local version directory via atomic rename.
Interrupted imports can be rerun safely. Download retries are bounded, and incomplete staging does
not become a published dataset. The repository has no scheduler, persistent execution
service, private broker connection, AI training loop or paper ledger at this stage.
