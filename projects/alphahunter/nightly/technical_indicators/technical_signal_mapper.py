"""Map raw `ta` indicators into AlphaHunter technical confirmation signals."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .technical_types import OHLCVBundle, TechnicalSignalRecord


def map_technical_signals(
    ticker: str,
    company_name: str,
    mode: str,
    ohlcv: OHLCVBundle,
    indicators: list[dict[str, Any]],
    config: dict[str, Any],
) -> TechnicalSignalRecord:
    by_name = {str(item.get("indicator_name")): item for item in indicators}
    latest_close = ohlcv.records[-1].close if ohlcv.records else None
    mapping = config.get("signal_mapping", {})
    record = TechnicalSignalRecord(
        ticker=ticker,
        company_name=company_name,
        generated_at=_utc_now(),
        mode=mode,
        price_history_days=ohlcv.price_history_days,
        price_data_freshness=ohlcv.freshness_status,
        raw_indicator_refs=[str(item.get("indicator_name")) for item in indicators if item.get("indicator_name")],
        indicator_errors=[str(item.get("error")) for item in indicators if item.get("error")],
        provider_calls_made=0,
        local_only_mode=True,
        notes=list(ohlcv.warnings),
    )
    if not ohlcv.dataframe_ready:
        _add_risk(record, "insufficient_history_risk")
        record.notes.extend(ohlcv.errors)
        _dedupe_record(record)
        return record

    sma20 = _latest(by_name, "sma_20")
    sma50 = _latest(by_name, "sma_50")
    sma200 = _latest(by_name, "sma_200")
    ema12 = _latest(by_name, "ema_12")
    ema26 = _latest(by_name, "ema_26")
    macd = _latest(by_name, "macd")
    macd_diff_change = _change5(by_name, "macd_diff")
    adx = _latest(by_name, "adx")
    aroon_up = _latest(by_name, "aroon_up")
    aroon_down = _latest(by_name, "aroon_down")
    psar = _latest(by_name, "psar")

    if latest_close is not None and sma20 is not None and latest_close > sma20:
        record.trend_signals.append("price_above_sma_20")
    if latest_close is not None and sma20 is not None and latest_close < sma20:
        record.trend_signals.append("price_below_sma_20")
    if latest_close is not None and sma50 is not None and latest_close > sma50:
        record.trend_signals.append("price_above_sma_50")
    if latest_close is not None and sma50 is not None and latest_close < sma50:
        record.trend_signals.append("price_below_sma_50")
    if latest_close is not None and sma200 is not None and latest_close > sma200:
        record.trend_signals.append("price_above_sma_200")
    if latest_close is not None and sma200 is not None and latest_close < sma200:
        record.trend_signals.append("price_below_sma_200")
    if sma20 is not None and sma50 is not None and sma20 > sma50:
        record.trend_signals.append("sma_20_above_sma_50")
    if sma50 is not None and sma200 is not None and sma50 > sma200:
        record.trend_signals.append("sma_50_above_sma_200")
    if ema12 is not None and ema26 is not None and ema12 > ema26:
        record.trend_signals.append("ema_12_above_ema_26")
    if macd is not None and macd > 0:
        record.trend_signals.append("macd_positive")
    if macd is not None and macd < 0:
        record.trend_signals.append("macd_negative")
    if macd_diff_change is not None and macd_diff_change > 0:
        record.trend_signals.append("macd_improving")
    if macd_diff_change is not None and macd_diff_change < 0:
        record.trend_signals.append("macd_deteriorating")
    if adx is not None and adx >= float(mapping.get("adx_trend_threshold", 20)):
        record.trend_signals.append("adx_trend_strength")
    if aroon_up is not None and aroon_down is not None and aroon_up > aroon_down:
        record.trend_signals.append("aroon_bullish")
    if aroon_up is not None and aroon_down is not None and aroon_down > aroon_up:
        record.trend_signals.append("aroon_bearish")
    if latest_close is not None and psar is not None and latest_close > psar:
        record.trend_signals.append("psar_bullish")
    if latest_close is not None and psar is not None and latest_close < psar:
        record.trend_signals.append("psar_bearish")
    _trend_state(record)

    rsi = _latest(by_name, "rsi")
    stoch_rsi = _latest(by_name, "stoch_rsi")
    roc = _latest(by_name, "roc")
    ppo = _latest(by_name, "ppo")
    williams_r = _latest(by_name, "williams_r")
    if rsi is not None:
        record.momentum_signals.append(f"rsi_value:{rsi:.1f}")
        if float(mapping.get("rsi_healthy_min", 50)) <= rsi <= float(mapping.get("rsi_healthy_max", 70)):
            record.momentum_signals.append("momentum_healthy")
        if rsi >= float(mapping.get("rsi_overextended", 80)):
            record.momentum_signals.append("momentum_overextended")
            _add_risk(record, "technical_overextension_risk")
        if rsi <= float(mapping.get("rsi_weak_max", 40)):
            record.momentum_signals.append("momentum_weak")
    if stoch_rsi is not None and stoch_rsi >= 0.9:
        record.momentum_signals.append(f"stoch_rsi_value:{stoch_rsi:.2f}")
        record.momentum_signals.append("stoch_rsi_overextended")
        _add_risk(record, "technical_overextension_risk")
    elif stoch_rsi is not None:
        record.momentum_signals.append(f"stoch_rsi_value:{stoch_rsi:.2f}")
    if roc is not None and roc > 0:
        record.momentum_signals.append("roc_positive")
    if ppo is not None and ppo > 0:
        record.momentum_signals.append("ppo_positive")
    if williams_r is not None and williams_r > -50:
        record.momentum_signals.append("williams_r_recovering")

    obv_change = _change5(by_name, "obv")
    mfi = _latest(by_name, "mfi")
    cmf = _latest(by_name, "cmf")
    vpt_change = _change5(by_name, "vpt")
    vwap = _latest(by_name, "vwap")
    if obv_change is not None and obv_change > 0:
        record.volume_signals.append("obv_rising")
    if obv_change is not None and obv_change < 0:
        record.volume_signals.append("obv_falling")
    if mfi is not None:
        record.volume_signals.append(f"mfi_value:{mfi:.1f}")
        if float(mapping.get("mfi_healthy_min", 40)) <= mfi <= float(mapping.get("mfi_healthy_max", 70)):
            record.volume_signals.append("mfi_healthy")
        if mfi >= float(mapping.get("mfi_overbought", 80)):
            record.volume_signals.append("mfi_overbought")
            _add_risk(record, "technical_overextension_risk")
    if cmf is not None and cmf > float(mapping.get("cmf_positive_threshold", 0)):
        record.volume_signals.append("cmf_positive")
    if cmf is not None and cmf < 0:
        record.volume_signals.append("cmf_negative")
    if vpt_change is not None and vpt_change > 0:
        record.volume_signals.append("vpt_rising")
    if vpt_change is not None and vpt_change < 0:
        record.volume_signals.append("vpt_falling")
    if latest_close is not None and vwap is not None and latest_close >= vwap:
        record.volume_signals.append("vwap_support")
    if latest_close is not None and vwap is not None and latest_close < vwap:
        record.volume_signals.append("price_below_vwap")
    if len(record.volume_signals) >= 2:
        record.volume_signals.append("volume_confirmed")
    else:
        record.volume_signals.append("volume_not_confirmed")

    atr = _latest(by_name, "atr")
    bb_high = _latest(by_name, "bollinger_high")
    bb_low = _latest(by_name, "bollinger_low")
    bb_width_change = _change5(by_name, "bollinger_width")
    donchian_high = _latest(by_name, "donchian_high")
    ulcer = _latest(by_name, "ulcer_index")
    if atr is not None and latest_close:
        atr_percent = (atr / latest_close) * 100
        record.volatility_signals.append(f"atr_percent:{atr_percent:.1f}")
        if atr_percent >= 6:
            _add_risk(record, "volatility_expanding")
    if latest_close is not None and bb_high is not None and latest_close > bb_high:
        record.volatility_signals.append("bollinger_overextended")
        _add_risk(record, "technical_overextension_risk")
    if latest_close is not None and bb_low is not None and latest_close < bb_low:
        record.volatility_signals.append("technical_deterioration_risk")
        _add_risk(record, "technical_deterioration_risk")
    if bb_width_change is not None and bb_width_change < 0:
        record.volatility_signals.append("bollinger_squeeze")
    if bb_width_change is not None and bb_width_change > 5:
        record.volatility_signals.append("volatility_expanding")
    if latest_close is not None and donchian_high is not None and latest_close >= donchian_high:
        record.volatility_signals.append("donchian_breakout")
        if "volume_confirmed" not in record.volume_signals:
            _add_risk(record, "donchian_breakout_without_volume_confirmation")
    if ulcer is not None and ulcer >= 10:
        record.volatility_signals.append(f"ulcer_index_value:{ulcer:.1f}")
        record.volatility_signals.append("ulcer_risk_elevated")
        _add_risk(record, "ulcer_risk_elevated")
    elif ulcer is not None:
        record.volatility_signals.append(f"ulcer_index_value:{ulcer:.1f}")
    _dedupe_record(record)
    return record


def _trend_state(record: TechnicalSignalRecord) -> None:
    positives = {"price_above_sma_50", "price_above_sma_200", "ema_12_above_ema_26", "macd_positive", "adx_trend_strength"}
    count = len(positives.intersection(record.trend_signals))
    if count >= 4:
        record.trend_signals.append("trend_confirmed")
    elif count >= 2:
        record.trend_signals.append("trend_mixed")
    else:
        record.trend_signals.append("trend_deteriorating")


def _latest(by_name: dict[str, dict[str, Any]], name: str) -> float | None:
    return _float(by_name.get(name, {}).get("latest_value"))


def _change5(by_name: dict[str, dict[str, Any]], name: str) -> float | None:
    return _float(by_name.get(name, {}).get("five_day_change"))


def _float(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _add_risk(record: TechnicalSignalRecord, risk: str) -> None:
    record.technical_risk_evidence_count[risk] = record.technical_risk_evidence_count.get(risk, 0) + 1
    if risk not in record.technical_risks:
        record.technical_risks.append(risk)


def _dedupe_record(record: TechnicalSignalRecord) -> None:
    for attr in [
        "trend_signals",
        "momentum_signals",
        "volume_signals",
        "volatility_signals",
        "technical_risks",
        "raw_indicator_refs",
        "indicator_errors",
        "notes",
    ]:
        values = getattr(record, attr)
        setattr(record, attr, list(dict.fromkeys(values)))
