"""Evidence scoring for calibrated directional signals."""

from __future__ import annotations

from typing import Any

from .calibration_types import DataReliabilityResult, EvidenceScoreBreakdown, RiskSeverityResult


def score_evidence(
    record: dict[str, Any],
    config: dict[str, Any],
    risk: RiskSeverityResult,
    reliability: DataReliabilityResult,
) -> EvidenceScoreBreakdown:
    drivers: list[str] = []
    penalties: list[str] = []
    notes: list[str] = []
    weights = config.get("weights", {})

    brain = _score_0_100(record.get("brain_v2_score") or record.get("base_score"))
    confidence = _confidence_100(record.get("confidence"))
    data_reliability = reliability.data_reliability_score
    trend = trend_confirmation_score(record)
    catalyst = catalyst_score(record)
    outcome = outcome_score(record)
    backtest = backtest_support_score(record)
    sector = sector_relative_score(record)

    positive = (
        brain * _weight(weights, "brain_score", 30)
        + confidence * _weight(weights, "confidence", 15)
        + data_reliability * _weight(weights, "data_reliability", 15)
        + trend * _weight(weights, "trend_confirmation", 15)
        + max(catalyst, 0) * _weight(weights, "catalyst", 10)
        + max(outcome, 0) * _weight(weights, "outcome", 7)
        + max(backtest, 0) * _weight(weights, "backtest", 5)
        + sector * _weight(weights, "sector_relative", 3)
    ) / max(1.0, sum(float(value) for value in weights.values()))

    negative = 0.0
    negative += min(60, risk.blocker_severity_score)
    negative += max(-catalyst, 0) * 0.20
    negative += max(-outcome, 0) * 0.18
    negative += max(-backtest, 0) * 0.10
    negative += max(0, 65 - data_reliability) * 0.35
    negative += max(0, 65 - confidence) * 0.20
    if _score_change(record) <= -8:
        negative += 15
        penalties.append("score deterioration")
    if _price_below_200dma(record):
        negative += 12
        penalties.append("price below 200DMA")
    for driver in _list(record.get("negative_drivers")):
        text = str(driver)
        normalized = text.lower().replace(" ", "_")
        if "dropped" in normalized and "top_25" in normalized:
            negative += 12
            penalties.append("dropped from Top 25")
        elif "weak_outcome" in normalized or "drawdown" in normalized:
            negative += 15
            penalties.append(text)

    if brain >= 85:
        drivers.append("strong_base_score")
    if trend >= 75:
        drivers.append("momentum_confirmation")
    if catalyst > 20:
        drivers.append("positive_catalyst")
    if outcome > 20:
        drivers.append("positive_outcome_history")
    if "confirmed_watchlist" in _bucket_names(record):
        drivers.append("confirmed_watchlist")
    if "breakout_watch" in _bucket_names(record):
        drivers.append("breakout_watch")
    if "new_entrants" in _bucket_names(record):
        drivers.append("new_entrant")
    if risk.moderate_risks:
        penalties.extend(risk.moderate_risks)
    if risk.severe_blockers:
        penalties.extend(risk.severe_blockers)

    return EvidenceScoreBreakdown(
        positive_evidence_score=round(max(0.0, min(100.0, positive)), 2),
        negative_evidence_score=round(max(0.0, min(100.0, negative)), 2),
        trend_confirmation_score=round(trend, 2),
        catalyst_score=round(catalyst, 2),
        outcome_score=round(outcome, 2),
        backtest_score=round(backtest, 2),
        drivers=_dedupe(drivers),
        penalties=_dedupe(penalties),
        notes=notes,
    )


def trend_confirmation_score(record: dict[str, Any]) -> float:
    provider = record.get("provider_quality_context") if isinstance(record.get("provider_quality_context"), dict) else {}
    signals = provider.get("signals", {}) if isinstance(provider.get("signals"), dict) else provider
    score = 50.0
    if signals.get("price_above_50dma") is True:
        score += 20
    elif signals.get("price_above_50dma") is False:
        score -= 20
    if signals.get("price_above_200dma") is True:
        score += 25
    elif signals.get("price_above_200dma") is False:
        score -= 25
    if "volume_surge_watch" in _bucket_names(record):
        score += 10
    if "breakout_watch" in _bucket_names(record):
        score += 12
    return max(0.0, min(100.0, score))


def catalyst_score(record: dict[str, Any]) -> float:
    context = record.get("news_catalyst_context") if isinstance(record.get("news_catalyst_context"), dict) else {}
    catalysts = context.get("catalysts", [])
    if not isinstance(catalysts, list) or not catalysts:
        return 0.0
    score = 0.0
    for catalyst in catalysts:
        if not isinstance(catalyst, dict):
            continue
        score += float(catalyst.get("catalyst_score_impact") or 0) * 10
        score += float(catalyst.get("risk_score_impact") or 0) * 10
    return max(-100.0, min(100.0, score))


def outcome_score(record: dict[str, Any]) -> float:
    outcome = record.get("outcome_context") if isinstance(record.get("outcome_context"), dict) else {}
    current_return = _number(outcome.get("current_return"))
    drawdown = _number(outcome.get("max_drawdown_since_selection") or outcome.get("max_drawdown"))
    score = 0.0
    if current_return is not None:
        score += max(-60, min(60, current_return * 600))
    if drawdown is not None and drawdown < -0.10:
        score -= min(40, abs(drawdown) * 250)
    if outcome.get("weak_outcome"):
        score -= 35
    return max(-100.0, min(100.0, score))


def backtest_support_score(record: dict[str, Any]) -> float:
    summary = record.get("backtest_context") if isinstance(record.get("backtest_context"), dict) else {}
    warnings = summary.get("sample_size_warnings", [])
    if not summary:
        return 0.0
    if summary.get("completed_candidate_windows", 0) == 0:
        return -5.0
    score = 10.0
    if summary.get("best_strategy_5d"):
        score += 12
    if warnings:
        score -= 8
    return max(-100.0, min(100.0, score))


def sector_relative_score(record: dict[str, Any]) -> float:
    supporting = record.get("supporting_fields") if isinstance(record.get("supporting_fields"), dict) else {}
    rank = supporting.get("rank") or record.get("rank")
    try:
        rank = int(rank)
    except (TypeError, ValueError):
        return 50.0
    if rank <= 5:
        return 90.0
    if rank <= 10:
        return 75.0
    if rank <= 25:
        return 55.0
    return 40.0


def _bucket_names(record: dict[str, Any]) -> set[str]:
    triage = record.get("triage_context") if isinstance(record.get("triage_context"), dict) else {}
    values = triage.get("bucket_names", [])
    return {str(value) for value in values} if isinstance(values, list) else set()


def _score_change(record: dict[str, Any]) -> float:
    supporting = record.get("supporting_fields") if isinstance(record.get("supporting_fields"), dict) else {}
    return _number(supporting.get("brain_score_change")) or 0.0


def _price_below_200dma(record: dict[str, Any]) -> bool:
    provider = record.get("provider_quality_context") if isinstance(record.get("provider_quality_context"), dict) else {}
    signals = provider.get("signals", {}) if isinstance(provider.get("signals"), dict) else provider
    return signals.get("price_above_200dma") is False


def _score_0_100(value: Any) -> float:
    number = _number(value)
    return max(0.0, min(100.0, number if number is not None else 0.0))


def _confidence_100(value: Any) -> float:
    number = _number(value)
    if number is None:
        return 0.0
    return number * 100 if number <= 1 else number


def _weight(weights: dict[str, Any], key: str, default: float) -> float:
    return float(weights.get(key, default))


def _number(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _dedupe(items: list[str]) -> list[str]:
    output: list[str] = []
    seen: set[str] = set()
    for item in items:
        if item and item not in seen:
            seen.add(item)
            output.append(item)
    return output
