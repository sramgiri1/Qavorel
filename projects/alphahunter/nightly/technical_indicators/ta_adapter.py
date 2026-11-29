"""Safe wrapper around the optional `ta` package."""

from __future__ import annotations

from importlib import import_module, metadata
from typing import Any, Callable

import pandas as pd

from .technical_types import RawIndicatorRecord


def ta_package_status() -> tuple[bool, str | None, str | None]:
    try:
        import_module("ta")
    except Exception as exc:
        return False, None, f"Technical indicators unavailable: install ta==0.11.0 ({type(exc).__name__})"
    try:
        version = metadata.version("ta")
    except Exception:
        version = "unknown"
    return True, version, None


def compute_ta_indicators(df: pd.DataFrame, config: dict[str, Any], ticker: str) -> dict[str, Any]:
    available, version, error = ta_package_status()
    if not available:
        return {"ta_available": False, "ta_version": version, "records": [], "errors": [error or "ta unavailable"]}
    trend = import_module("ta.trend")
    momentum = import_module("ta.momentum")
    volume = import_module("ta.volume")
    volatility = import_module("ta.volatility")
    close = df["Close"]
    high = df["High"]
    low = df["Low"]
    vol = df["Volume"]
    records: list[RawIndicatorRecord] = []
    indicators = config.get("indicators", {})

    trend_cfg = indicators.get("trend", {})
    if trend_cfg.get("enabled", True):
        for window in trend_cfg.get("sma_windows", [20, 50, 200]):
            _add(records, ticker, "trend", f"sma_{window}", lambda w=window: trend.SMAIndicator(close=close, window=w).sma_indicator())
        for window in trend_cfg.get("ema_windows", [12, 26]):
            _add(records, ticker, "trend", f"ema_{window}", lambda w=window: trend.EMAIndicator(close=close, window=w).ema_indicator())
        if trend_cfg.get("macd", True):
            _add(records, ticker, "trend", "macd", lambda: trend.MACD(close=close).macd())
            _add(records, ticker, "trend", "macd_signal", lambda: trend.MACD(close=close).macd_signal())
            _add(records, ticker, "trend", "macd_diff", lambda: trend.MACD(close=close).macd_diff())
        if trend_cfg.get("adx", True):
            _add(records, ticker, "trend", "adx", lambda: trend.ADXIndicator(high=high, low=low, close=close).adx())
        if trend_cfg.get("aroon", True):
            _add(records, ticker, "trend", "aroon_up", lambda: _aroon(trend, high, low, close, "up"))
            _add(records, ticker, "trend", "aroon_down", lambda: _aroon(trend, high, low, close, "down"))
        if trend_cfg.get("psar", True):
            _add(records, ticker, "trend", "psar", lambda: trend.PSARIndicator(high=high, low=low, close=close).psar())

    momentum_cfg = indicators.get("momentum", {})
    if momentum_cfg.get("enabled", True):
        if momentum_cfg.get("rsi", True):
            _add(records, ticker, "momentum", "rsi", lambda: momentum.RSIIndicator(close=close).rsi())
        if momentum_cfg.get("stoch_rsi", True):
            _add(records, ticker, "momentum", "stoch_rsi", lambda: momentum.StochRSIIndicator(close=close).stochrsi())
        if momentum_cfg.get("roc", True):
            _add(records, ticker, "momentum", "roc", lambda: momentum.ROCIndicator(close=close).roc())
        if momentum_cfg.get("ppo", True):
            _add(records, ticker, "momentum", "ppo", lambda: momentum.PercentagePriceOscillator(close=close).ppo())
        if momentum_cfg.get("williams_r", True):
            _add(records, ticker, "momentum", "williams_r", lambda: momentum.WilliamsRIndicator(high=high, low=low, close=close).williams_r())

    volume_cfg = indicators.get("volume", {})
    if volume_cfg.get("enabled", True):
        if volume_cfg.get("obv", True):
            _add(records, ticker, "volume", "obv", lambda: volume.OnBalanceVolumeIndicator(close=close, volume=vol).on_balance_volume())
        if volume_cfg.get("mfi", True):
            _add(records, ticker, "volume", "mfi", lambda: volume.MFIIndicator(high=high, low=low, close=close, volume=vol).money_flow_index())
        if volume_cfg.get("cmf", True):
            _add(records, ticker, "volume", "cmf", lambda: volume.ChaikinMoneyFlowIndicator(high=high, low=low, close=close, volume=vol).chaikin_money_flow())
        if volume_cfg.get("vpt", True):
            _add(records, ticker, "volume", "vpt", lambda: volume.VolumePriceTrendIndicator(close=close, volume=vol).volume_price_trend())
        if volume_cfg.get("vwap", True):
            _add(records, ticker, "volume", "vwap", lambda: volume.VolumeWeightedAveragePrice(high=high, low=low, close=close, volume=vol).volume_weighted_average_price())

    volatility_cfg = indicators.get("volatility", {})
    if volatility_cfg.get("enabled", True):
        if volatility_cfg.get("atr", True):
            _add(records, ticker, "volatility", "atr", lambda: volatility.AverageTrueRange(high=high, low=low, close=close).average_true_range())
        if volatility_cfg.get("bollinger", True):
            _add(records, ticker, "volatility", "bollinger_high", lambda: volatility.BollingerBands(close=close).bollinger_hband())
            _add(records, ticker, "volatility", "bollinger_low", lambda: volatility.BollingerBands(close=close).bollinger_lband())
            _add(records, ticker, "volatility", "bollinger_width", lambda: volatility.BollingerBands(close=close).bollinger_wband())
        if volatility_cfg.get("donchian", True):
            _add(records, ticker, "volatility", "donchian_high", lambda: volatility.DonchianChannel(high=high, low=low, close=close).donchian_channel_hband())
            _add(records, ticker, "volatility", "donchian_low", lambda: volatility.DonchianChannel(high=high, low=low, close=close).donchian_channel_lband())
        if volatility_cfg.get("ulcer_index", True):
            _add(records, ticker, "volatility", "ulcer_index", lambda: volatility.UlcerIndex(close=close).ulcer_index())

    return {
        "ta_available": True,
        "ta_version": version,
        "records": [record.to_dict() for record in records],
        "errors": [record.error for record in records if record.error],
    }


def _add(records: list[RawIndicatorRecord], ticker: str, group: str, name: str, func: Callable[[], Any]) -> None:
    try:
        series = func()
        records.append(_series_record(ticker, group, name, series))
    except Exception as exc:
        records.append(RawIndicatorRecord(ticker=ticker, indicator_group=group, indicator_name=name, error=f"{type(exc).__name__}: {exc}"))


def _series_record(ticker: str, group: str, name: str, value: Any) -> RawIndicatorRecord:
    series = value if isinstance(value, pd.Series) else pd.Series(value)
    return RawIndicatorRecord(
        ticker=ticker,
        indicator_group=group,
        indicator_name=name,
        latest_value=_value_at(series, -1),
        previous_value=_value_at(series, -2),
        five_day_change=_change(series, 5),
        twenty_day_change=_change(series, 20),
        nan_count=int(series.isna().sum()),
    )


def _aroon(module: Any, high: pd.Series, low: pd.Series, close: pd.Series, side: str) -> Any:
    cls = getattr(module, "AroonIndicator")
    try:
        indicator = cls(high=high, low=low)
    except TypeError:
        indicator = cls(close=close)
    return indicator.aroon_up() if side == "up" else indicator.aroon_down()


def _value_at(series: pd.Series, offset: int) -> float | None:
    try:
        value = series.iloc[offset]
        if pd.isna(value):
            return None
        return float(value)
    except Exception:
        return None


def _change(series: pd.Series, days: int) -> float | None:
    latest = _value_at(series, -1)
    prior = _value_at(series, -days - 1)
    if latest is None or prior is None:
        return None
    return latest - prior

