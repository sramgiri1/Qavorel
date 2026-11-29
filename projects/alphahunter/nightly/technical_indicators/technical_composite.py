"""Composite technical confirmation scoring."""

from __future__ import annotations

from typing import Any

from .technical_types import TechnicalCompositeRecord, TechnicalSignalRecord


def compute_technical_composite(signal: TechnicalSignalRecord, config: dict[str, Any]) -> TechnicalCompositeRecord:
    risks = _dedupe(signal.technical_risks)
    risk_counts = dict(signal.technical_risk_evidence_count)
    if "insufficient_history_risk" in risks or signal.price_history_days <= 0:
        return TechnicalCompositeRecord(
            ticker=signal.ticker,
            company_name=signal.company_name,
            technical_confirmation_label="Insufficient Technical Data",
            technical_confirmation_subtype="",
            technical_risk_category="Insufficient History",
            technical_signal_summary="Insufficient local OHLCV history for technical confirmation.",
            insufficient_data=True,
            price_history_days=signal.price_history_days,
            provider_calls_made=0,
            top_negative_technical_factors=risks or ["insufficient_history_risk"],
            technical_risk_evidence_count=risk_counts,
        )

    trend_score = _score(signal.trend_signals, {
        "price_above_sma_50": 20,
        "price_above_sma_200": 25,
        "macd_positive": 15,
        "macd_improving": 10,
        "adx_trend_strength": 15,
        "aroon_bullish": 15,
        "psar_bullish": 15,
    })
    momentum_score = _score(signal.momentum_signals, {
        "momentum_healthy": 35,
        "roc_positive": 20,
        "ppo_positive": 20,
        "williams_r_recovering": 15,
    })
    if "stoch_rsi_overextended" not in signal.momentum_signals:
        momentum_score += 10
    if "momentum_overextended" in signal.momentum_signals:
        momentum_score -= 20
    volume_score = _score(signal.volume_signals, {
        "obv_rising": 25,
        "cmf_positive": 25,
        "mfi_healthy": 20,
        "vpt_rising": 15,
        "vwap_support": 15,
    })
    volatility_score = _score(risks + signal.volatility_signals, {
        "volatility_expanding": 20,
        "bollinger_overextended": 25,
        "ulcer_risk_elevated": 30,
        "donchian_breakout_without_volume_confirmation": 10,
        "technical_overextension_risk": 25,
        "technical_deterioration_risk": 35,
    })
    weights = config.get("composite_weights", {})
    composite = (
        _clamp(trend_score) * float(weights.get("trend", 35)) / 100
        + _clamp(momentum_score) * float(weights.get("momentum", 25)) / 100
        + _clamp(volume_score) * float(weights.get("volume_confirmation", 25)) / 100
        + (100 - _clamp(volatility_score)) * float(weights.get("volatility_risk", 15)) / 100
    )
    composite = _clamp(composite)
    trend_score = _clamp(trend_score)
    momentum_score = _clamp(momentum_score)
    volume_score = _clamp(volume_score)
    volatility_score = _clamp(volatility_score)

    conflicts = _detect_conflicts(signal, composite, trend_score, momentum_score, volume_score, volatility_score)
    label, subtype, risk_category = _label(signal, composite, trend_score, momentum_score, volume_score, volatility_score, risks, conflicts)
    positives = _positive_factors(signal)
    negatives = _negative_factors(signal, risks)
    summary = _summary(label, subtype, risk_category, signal, positives, negatives, conflicts)
    return TechnicalCompositeRecord(
        ticker=signal.ticker,
        company_name=signal.company_name,
        trend_score=round(trend_score, 2),
        momentum_score=round(momentum_score, 2),
        volume_confirmation_score=round(volume_score, 2),
        volatility_risk_score=round(volatility_score, 2),
        technical_composite_score=round(composite, 2),
        technical_confirmation_label=label,
        technical_confirmation_subtype=subtype,
        technical_risk_category=risk_category,
        technical_signal_summary=summary,
        top_positive_technical_factors=positives[:6],
        top_negative_technical_factors=negatives[:6],
        technical_risk_evidence_count=risk_counts,
        technical_conflicts=conflicts,
        technical_conflict_count=len(conflicts),
        technical_conflict_summary=_conflict_summary(conflicts),
        insufficient_data=False,
        price_history_days=signal.price_history_days,
        provider_calls_made=0,
    )


def _score(signals: list[str], weights: dict[str, int]) -> float:
    total = 0.0
    for signal in _dedupe(signals):
        total += weights.get(signal, 0)
    return total


def _positive_factors(signal: TechnicalSignalRecord) -> list[str]:
    selected = []
    for group in (signal.trend_signals, signal.momentum_signals, signal.volume_signals, signal.volatility_signals):
        for item in group:
            if (
                "deteriorating" not in item
                and "bearish" not in item
                and "risk" not in item
                and "overextended" not in item
                and "not_confirmed" not in item
                and "below" not in item
                and not item.endswith("_falling")
            ):
                selected.append(item)
    return _dedupe(selected)


def _negative_factors(signal: TechnicalSignalRecord, risks: list[str]) -> list[str]:
    negatives = list(risks)
    for group in (signal.trend_signals, signal.momentum_signals, signal.volume_signals, signal.volatility_signals):
        for item in group:
            if any(marker in item for marker in ["weak", "overextended", "deteriorating", "bearish", "below", "not_confirmed", "falling", "negative"]):
                negatives.append(item)
    return _dedupe(negatives)


def _label(
    signal: TechnicalSignalRecord,
    score: float,
    trend_score: float,
    momentum_score: float,
    volume_score: float,
    volatility_risk: float,
    risks: list[str],
    conflicts: list[str],
) -> tuple[str, str, str]:
    overextended = _has_overextension(signal, risks)
    deterioration = _has_deterioration(signal)
    clean_blocked = _has_clean_blocker(signal, risks)
    if deterioration and (score < 65 or _deterioration_factor_count(signal) >= 3):
        return "Deterioration Risk", _deterioration_subtype(signal), "Deterioration"
    if _severe_overextension(signal, volatility_risk, risks):
        return "Overextended Risk", _overextension_subtype(signal, volatility_risk), _overextension_category(signal, volatility_risk)
    clean_strong = (
        score >= 80
        and trend_score >= 75
        and volume_score >= 60
        and volatility_risk < 50
        and not overextended
        and not deterioration
        and "ulcer_risk_elevated" not in risks
        and not clean_blocked
    )
    if clean_strong:
        return "Strong Technical Confirmation", "Clean", ""
    if score >= 65:
        if risks or conflicts or volatility_risk >= 50 or clean_blocked:
            return "Positive Technical Confirmation", "With Risk", _primary_risk_category(signal, volatility_risk, risks)
        return "Positive Technical Confirmation", "Clean", ""
    if score >= 45 or len(conflicts) >= 2:
        subtype = "Deteriorating" if deterioration else "Overextended" if overextended else "Improving"
        return "Mixed Technical Setup", subtype, _primary_risk_category(signal, volatility_risk, risks)
    return "Weak Technical Setup", "Watch Risk", _primary_risk_category(signal, volatility_risk, risks)


def _summary(
    label: str,
    subtype: str,
    risk_category: str,
    signal: TechnicalSignalRecord,
    positives: list[str],
    negatives: list[str],
    conflicts: list[str],
) -> str:
    if label == "Overextended Risk":
        return _overextension_summary(signal)
    if label == "Deterioration Risk":
        reasons = _deterioration_reasons(signal)
        return f"Deterioration risk: {', '.join(reasons[:3])}."
    if subtype == "With Risk":
        risk_text = _risk_phrase(signal, negatives)
        return f"{label} - With Risk: trend/confirmation is constructive, but {risk_text}."
    if label == "Mixed Technical Setup":
        conflict_text = _conflict_summary(conflicts)
        if conflict_text:
            return f"Mixed Technical Setup - {subtype}: {conflict_text}."
        return f"Mixed Technical Setup - {subtype}: positives include {', '.join(positives[:2])}; risks include {', '.join(negatives[:2])}."
    if label == "Weak Technical Setup":
        return f"Weak Technical Setup - Watch Risk: risks include {', '.join(negatives[:3]) or 'low technical confirmation'}."
    if positives and not negatives:
        return f"{label} - {subtype}: {', '.join(positives[:3])}."
    if positives and negatives:
        return f"{label} - {subtype}: positives include {', '.join(positives[:2])}; risks include {', '.join(negatives[:2])}."
    return f"{label}{(' - ' + subtype) if subtype else ''}{(': ' + risk_category) if risk_category else ''}."


def _overextension_summary(signal: TechnicalSignalRecord) -> str:
    reasons = []
    rsi = _prefixed_float(signal.momentum_signals, "rsi_value:")
    stoch = _prefixed_float(signal.momentum_signals, "stoch_rsi_value:")
    mfi = _prefixed_float(signal.volume_signals, "mfi_value:")
    atr = _prefixed_float(signal.volatility_signals, "atr_percent:")
    ulcer = _prefixed_float(signal.volatility_signals, "ulcer_index_value:")
    if rsi is not None and rsi >= 80:
        reasons.append(f"RSI is above 80 ({rsi:.1f})")
    if stoch is not None and stoch >= 0.9:
        reasons.append("Stoch RSI is pinned near the upper range")
    if "bollinger_overextended" in signal.volatility_signals:
        reasons.append("price is above the upper Bollinger band")
    if atr is not None and atr >= 6:
        reasons.append(f"ATR is elevated at {atr:.1f}%")
    if ulcer is not None and ulcer >= 10:
        reasons.append(f"Ulcer risk is elevated ({ulcer:.1f})")
    if mfi is not None and mfi >= 80:
        reasons.append(f"MFI is overbought ({mfi:.1f})")
    if "donchian_breakout_without_volume_confirmation" in signal.technical_risks:
        reasons.append("Donchian breakout lacks volume confirmation")
    if not reasons:
        reasons.append("momentum or volatility conditions indicate overextension")
    return "Overextended risk: " + "; ".join(reasons[:5]) + "."


def _risk_phrase(signal: TechnicalSignalRecord, negatives: list[str]) -> str:
    if _has_overextension(signal, signal.technical_risks):
        return _overextension_summary(signal).replace("Overextended risk: ", "").rstrip(".")
    if "ulcer_risk_elevated" in signal.technical_risks:
        return "Ulcer risk is elevated"
    if "volume_not_confirmed" in negatives:
        return "volume confirmation is weak"
    if negatives:
        return ", ".join(negatives[:2])
    return "technical risk flags are present"


def _detect_conflicts(
    signal: TechnicalSignalRecord,
    composite: float,
    trend_score: float,
    momentum_score: float,
    volume_score: float,
    volatility_risk: float,
) -> list[str]:
    conflicts: list[str] = []
    risks = set(signal.technical_risks)
    if trend_score >= 75 and _has_overextension(signal, list(risks)):
        conflicts.append("strong_trend_but_overextended")
    if trend_score >= 75 and volume_score < 45:
        conflicts.append("strong_trend_but_weak_volume")
    if momentum_score >= 65 and volatility_risk >= 60:
        conflicts.append("positive_momentum_but_high_volatility")
    if (
        {"price_above_sma_50", "price_above_sma_200"}.issubset(set(signal.trend_signals))
        and "macd_deteriorating" in signal.trend_signals
    ):
        conflicts.append("price_above_moving_averages_but_macd_deteriorating")
    if "donchian_breakout_without_volume_confirmation" in risks:
        conflicts.append("breakout_without_volume_confirmation")
    if "trend_confirmed" in signal.trend_signals and ("momentum_weak" in signal.momentum_signals or momentum_score < 45):
        conflicts.append("trend_confirmed_but_momentum_fading")
    if composite >= 80 and volatility_risk >= 50:
        conflicts.append("high_composite_but_high_risk")
    return _dedupe(conflicts)


def _conflict_summary(conflicts: list[str]) -> str:
    if not conflicts:
        return ""
    labels = {
        "strong_trend_but_overextended": "strong trend is paired with overextension risk",
        "strong_trend_but_weak_volume": "strong trend lacks volume confirmation",
        "positive_momentum_but_high_volatility": "positive momentum is paired with high volatility",
        "price_above_moving_averages_but_macd_deteriorating": "price is above key averages but MACD is deteriorating",
        "breakout_without_volume_confirmation": "breakout lacks volume confirmation",
        "trend_confirmed_but_momentum_fading": "confirmed trend has fading momentum",
        "high_composite_but_high_risk": "high composite score has elevated risk",
    }
    return "; ".join(labels.get(item, item.replace("_", " ")) for item in conflicts[:3])


def _has_overextension(signal: TechnicalSignalRecord, risks: list[str]) -> bool:
    return (
        "technical_overextension_risk" in risks
        or "momentum_overextended" in signal.momentum_signals
        or "stoch_rsi_overextended" in signal.momentum_signals
        or "mfi_overbought" in signal.volume_signals
        or "bollinger_overextended" in signal.volatility_signals
    )


def _severe_overextension(signal: TechnicalSignalRecord, volatility_risk: float, risks: list[str]) -> bool:
    return (
        volatility_risk >= 75
        or ("stoch_rsi_overextended" in signal.momentum_signals and ("momentum_overextended" in signal.momentum_signals or "ulcer_risk_elevated" in risks))
        or ("ulcer_risk_elevated" in risks and volatility_risk >= 50)
    )


def _overextension_subtype(signal: TechnicalSignalRecord, volatility_risk: float) -> str:
    momentum = "momentum_overextended" in signal.momentum_signals or "stoch_rsi_overextended" in signal.momentum_signals
    volatility = volatility_risk >= 50 or "bollinger_overextended" in signal.volatility_signals or "ulcer_risk_elevated" in signal.technical_risks
    if momentum and volatility:
        return "Momentum and Volatility"
    if volatility:
        return "Volatility"
    return "Momentum"


def _overextension_category(signal: TechnicalSignalRecord, volatility_risk: float) -> str:
    subtype = _overextension_subtype(signal, volatility_risk)
    return f"{subtype} Overextension"


def _primary_risk_category(signal: TechnicalSignalRecord, volatility_risk: float, risks: list[str]) -> str:
    if _has_overextension(signal, risks):
        return _overextension_category(signal, volatility_risk)
    if "technical_deterioration_risk" in risks or _has_deterioration(signal):
        return "Deterioration"
    if volatility_risk >= 50:
        return "Volatility Risk"
    if "volume_not_confirmed" in signal.volume_signals:
        return "Weak Volume Confirmation"
    if any(item in signal.volume_signals for item in ["obv_falling", "cmf_negative", "price_below_vwap"]):
        return "Volume Deterioration"
    if "macd_deteriorating" in signal.trend_signals:
        return "Trend Deterioration"
    return ""


def _has_clean_blocker(signal: TechnicalSignalRecord, risks: list[str]) -> bool:
    if risks:
        return True
    return any(
        item in signal.trend_signals + signal.volume_signals + signal.momentum_signals
        for item in [
            "macd_deteriorating",
            "macd_negative",
            "obv_falling",
            "cmf_negative",
            "price_below_vwap",
            "volume_not_confirmed",
            "momentum_weak",
        ]
    )


def _has_deterioration(signal: TechnicalSignalRecord) -> bool:
    return _deterioration_factor_count(signal) >= 2 or "technical_deterioration_risk" in signal.technical_risks


def _deterioration_factor_count(signal: TechnicalSignalRecord) -> int:
    factors = {
        "macd_negative",
        "macd_deteriorating",
        "price_below_sma_50",
        "price_below_sma_200",
        "psar_bearish",
        "aroon_bearish",
    }.intersection(signal.trend_signals)
    factors.update({"momentum_weak"}.intersection(signal.momentum_signals))
    factors.update({"obv_falling", "cmf_negative", "price_below_vwap"}.intersection(signal.volume_signals))
    factors.update({"technical_deterioration_risk"}.intersection(signal.volatility_signals + signal.technical_risks))
    return len(factors)


def _deterioration_subtype(signal: TechnicalSignalRecord) -> str:
    if any(item in signal.trend_signals for item in ["price_below_sma_50", "price_below_sma_200", "macd_negative", "psar_bearish"]):
        return "Trend"
    if "momentum_weak" in signal.momentum_signals:
        return "Momentum"
    if any(item in signal.volume_signals for item in ["obv_falling", "cmf_negative", "price_below_vwap"]):
        return "Volume"
    return "Trend"


def _deterioration_reasons(signal: TechnicalSignalRecord) -> list[str]:
    reasons = []
    if "macd_negative" in signal.trend_signals or "macd_deteriorating" in signal.trend_signals:
        reasons.append("MACD is negative or deteriorating")
    if "price_below_sma_50" in signal.trend_signals:
        reasons.append("price is below the 50-day average")
    if "price_below_sma_200" in signal.trend_signals:
        reasons.append("price is below the 200-day average")
    if "momentum_weak" in signal.momentum_signals:
        reasons.append("RSI momentum is weak")
    if "obv_falling" in signal.volume_signals or "cmf_negative" in signal.volume_signals:
        reasons.append("volume flow is weakening")
    if not reasons:
        reasons.append("current technical state is deteriorating")
    return reasons


def _prefixed_float(values: list[str], prefix: str) -> float | None:
    for value in values:
        if not str(value).startswith(prefix):
            continue
        try:
            return float(str(value).split(":", 1)[1])
        except (IndexError, TypeError, ValueError):
            return None
    return None


def _dedupe(values: list[str]) -> list[str]:
    return list(dict.fromkeys(str(value) for value in values if value))


def _clamp(value: Any) -> float:
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return 0.0
    return max(0.0, min(100.0, numeric))
