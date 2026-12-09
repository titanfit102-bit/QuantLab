"""Prespecified long-only rules for the exploratory QL-EXPLORATORY-001 suite."""

import numpy as np
from pandas import DataFrame
import talib.abstract as ta

from freqtrade.strategy import IStrategy


class ResearchRule(IStrategy):
    INTERFACE_VERSION = 3
    timeframe = "1h"
    can_short = False
    startup_candle_count = 72
    minimal_roi = {}
    stoploss = -0.05
    process_only_new_candles = True
    use_exit_signal = True

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe.loc[dataframe["entry"] & (dataframe["volume"] > 0), "enter_long"] = 1
        return dataframe

    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe.loc[dataframe["exit"] & (dataframe["volume"] > 0), "exit_long"] = 1
        return dataframe


class Momentum24(ResearchRule):
    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        momentum = dataframe["close"].pct_change(24)
        dataframe["entry"] = (momentum > 0.02) & (momentum.shift(1) <= 0.02)
        dataframe["exit"] = momentum <= 0
        return dataframe


class RangeReversion(ResearchRule):
    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        low = dataframe["low"].rolling(24).min().shift(1)
        high = dataframe["high"].rolling(24).max().shift(1)
        dataframe["entry"] = dataframe["close"] < low * 0.995
        dataframe["exit"] = dataframe["close"] >= (high + low) / 2
        return dataframe


class EmaTrend(ResearchRule):
    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        fast = ta.EMA(dataframe, timeperiod=24)
        slow = ta.EMA(dataframe, timeperiod=72)
        trending = (fast > slow) & (ta.ADX(dataframe, timeperiod=14) >= 25)
        dataframe["entry"] = trending & ~trending.shift(1, fill_value=False)
        dataframe["exit"] = fast <= slow
        return dataframe


class DonchianBreakout(ResearchRule):
    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        high = dataframe["high"].rolling(24).max().shift(1)
        low = dataframe["low"].rolling(12).min().shift(1)
        dataframe["entry"] = dataframe["close"] > high
        dataframe["exit"] = dataframe["close"] < low
        return dataframe


class RsiRecovery(ResearchRule):
    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        rsi = ta.RSI(dataframe, timeperiod=14)
        dataframe["entry"] = (rsi > 30) & (rsi.shift(1) <= 30)
        dataframe["exit"] = rsi >= 55
        return dataframe


class MacdCross(ResearchRule):
    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        macd = ta.MACD(dataframe, fastperiod=12, slowperiod=26, signalperiod=9)
        diff = macd["macd"] - macd["macdsignal"]
        dataframe["entry"] = (diff > 0) & (diff.shift(1) <= 0)
        dataframe["exit"] = (diff < 0) & (diff.shift(1) >= 0)
        return dataframe


class VolatilityExpansion(ResearchRule):
    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        atr = ta.ATR(dataframe, timeperiod=14)
        threshold = dataframe["close"].shift(1) + 1.5 * atr.shift(1)
        expanding = (dataframe["close"] > threshold) & (atr > atr.shift(1).rolling(24).mean())
        dataframe["entry"] = expanding & ~expanding.shift(1, fill_value=False)
        dataframe["exit"] = dataframe["close"] < ta.EMA(dataframe, timeperiod=12)
        return dataframe


class ReturnShock(ResearchRule):
    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        returns = np.log(dataframe["close"]).diff()
        previous = returns.shift(1).rolling(48)
        threshold = previous.mean() - 2.5 * previous.std(ddof=1)
        dataframe["entry"] = returns <= threshold
        dataframe["exit"] = dataframe["close"] >= ta.EMA(dataframe, timeperiod=12)
        return dataframe
