"""Risk diagnostics for calibrated nightly output."""

from __future__ import annotations

from typing import Any

from .calibration_types import RiskDiagnostic


def build_risk_diagnostics(candidates: list[dict[str, Any]], config: dict[str, Any]) -> dict[str, Any]:
    groups = {
        "low_confidence_candidates": [item for item in candidates if item.get("confidence", 1) < config.get("thresholds", {}).get("minimum_confidence", 0.65)],
        "low_data_quality_candidates": [item for item in candidates if _lt(item.get("signals", {}).get("provider_quality_score"), config.get("thresholds", {}).get("minimum_data_quality", 0.65))],
        "missing_fundamentals_candidates": [item for item in candidates if "missing_fundamentals" in item.get("risk_flags", [])],
        "liquidity_warning_candidates": [item for item in candidates if "low_liquidity" in item.get("risk_flags", [])],
        "extended_momentum_candidates": [item for item in candidates if _gt(item.get("signals", {}).get("price_return_1m"), config.get("thresholds", {}).get("maximum_1m_return_without_warning", 0.50)) or _gt(item.get("signals", {}).get("price_return_3m"), config.get("thresholds", {}).get("maximum_3m_return_without_warning", 1.20))],
        "provider_conflict_candidates": [item for item in candidates if item.get("signals", {}).get("provider_conflicts")],
        "high_risk_candidates": [item for item in candidates if len(item.get("risk_flags", [])) >= 3 or item.get("brain_v2", {}).get("risk_penalty_component", 0) <= -10],
    }
    metrics = [
        _metric("low_confidence_count", groups["low_confidence_candidates"]),
        _metric("low_data_quality_count", groups["low_data_quality_candidates"]),
        _metric("missing_fundamentals_count", groups["missing_fundamentals_candidates"]),
        _metric("price_below_200dma_count", [item for item in candidates if "price_below_200dma" in item.get("risk_flags", [])]),
        _metric("far_below_52w_high_count", [item for item in candidates if _lt(item.get("signals", {}).get("distance_from_52_week_high"), config.get("thresholds", {}).get("maximum_distance_from_52w_high", -0.35))]),
        _metric("negative_free_cash_flow_count", [item for item in candidates if "negative_free_cash_flow" in item.get("risk_flags", [])]),
        _metric("high_debt_count", [item for item in candidates if "high_debt_to_equity" in item.get("risk_flags", [])]),
        _metric("low_liquidity_count", groups["liquidity_warning_candidates"]),
        _metric("provider_conflict_count", groups["provider_conflict_candidates"]),
        _metric("extreme_runup_count", groups["extended_momentum_candidates"]),
        _metric("data_fetch_error_count", []),
    ]
    return {
        "metrics": [item.to_dict() for item in metrics],
        "sections": {name: [_brief(item) for item in items] for name, items in groups.items()},
    }


def _metric(name: str, candidates: list[dict[str, Any]]) -> RiskDiagnostic:
    count = len(candidates)
    severity = "high" if count >= 5 else "medium" if count >= 2 else "low"
    return RiskDiagnostic(name, count, [item.get("ticker", "") for item in candidates], severity)


def _brief(candidate: dict[str, Any]) -> dict[str, Any]:
    return {
        "ticker": candidate.get("ticker"),
        "score": candidate.get("score"),
        "brain_v2_score": candidate.get("brain_v2", {}).get("brain_v2_score"),
        "confidence": candidate.get("confidence"),
        "risk_flags": candidate.get("risk_flags", []),
    }


def _lt(value: Any, threshold: float) -> bool:
    return isinstance(value, (int, float)) and value < threshold


def _gt(value: Any, threshold: float) -> bool:
    return isinstance(value, (int, float)) and value > threshold

