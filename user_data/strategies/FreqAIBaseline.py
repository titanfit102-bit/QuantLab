"""Public FreqAI exploration on completed hourly BTC/EUR candles."""

from pandas import DataFrame
import talib.abstract as ta

from freqtrade.strategy import IStrategy


class FreqAIBaseline(IStrategy):
    INTERFACE_VERSION = 3
    timeframe = "1h"
    can_short = False
    startup_candle_count = 72
    minimal_roi = {}
    stoploss = -0.05
    process_only_new_candles = True
    use_exit_signal = True

    def feature_engineering_standard(self, dataframe: DataFrame, **kwargs) -> DataFrame:
        close = dataframe["close"]
        dataframe["%-return_1"] = close.pct_change(1)
        dataframe["%-return_6"] = close.pct_change(6)
        dataframe["%-return_24"] = close.pct_change(24)
        dataframe["%-relative_atr"] = ta.ATR(dataframe, timeperiod=14) / close
        dataframe["%-ema_spread"] = (ta.EMA(dataframe, timeperiod=12) - ta.EMA(dataframe, timeperiod=48)) / close
        dataframe["%-relative_volume"] = dataframe["volume"] / dataframe["volume"].rolling(24).mean()
        dataframe["%-rsi"] = ta.RSI(dataframe, timeperiod=14) / 100
        return dataframe

    def set_freqai_targets(self, dataframe: DataFrame, **kwargs) -> DataFrame:
        horizon = self.config["freqai"]["feature_parameters"]["label_period_candles"]
        # FreqAI truncates data at the training cutoff before calling this method.
        dataframe["&-return"] = dataframe["close"].shift(-horizon) / dataframe["close"] - 1
        return dataframe

    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        return self.freqai.start(dataframe, metadata, self)

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        threshold = self.config["freqai"]["quantlab_entry_forecast_threshold"]
        enter = (dataframe["do_predict"] == 1) & (dataframe["&-return"] > threshold)
        dataframe.loc[enter & (dataframe["volume"] > 0), "enter_long"] = 1
        return dataframe

    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        threshold = self.config["freqai"]["quantlab_exit_forecast_threshold"]
        exit_signal = (dataframe["do_predict"] == 1) & (dataframe["&-return"] < threshold)
        dataframe.loc[exit_signal & (dataframe["volume"] > 0), "exit_long"] = 1
        return dataframe
