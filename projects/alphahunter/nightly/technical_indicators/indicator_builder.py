"""Build shadow-mode technical indicators from local AlphaHunter outputs."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .ohlcv_adapter import build_ohlcv_bundle, load_candidate_records
from .ta_adapter import compute_ta_indicators, ta_package_status
from .technical_composite import compute_technical_composite
from .technical_signal_mapper import map_technical_signals
from .technical_types import TechnicalCompositeRecord, TechnicalSignalRecord


def build_technical_indicators(config: dict[str, Any]) -> dict[str, Any]:
    generated_at = _utc_now()
    candidates = load_candidate_records(config)
    ta_available, ta_version, ta_error = ta_package_status()
    warnings: list[str] = []
    errors: list[str] = []
    indicators: list[dict[str, Any]] = []
    signals: list[dict[str, Any]] = []
    composites: list[dict[str, Any]] = []
    if ta_error:
        warnings.append(ta_error)
    for candidate in candidates:
        ticker = _ticker(candidate)
        if not ticker:
            continue
        company_name = str(candidate.get("company_name") or candidate.get("name") or "")
        ohlcv, df = build_ohlcv_bundle(ticker, candidate, config)
        if not ta_available:
            signal = _unavailable_signal(generated_at, ticker, company_name, config, ohlcv, ta_error or "ta unavailable")
            composite = _unavailable_composite(ticker, company_name, ohlcv.price_history_days)
            signals.append(signal.to_dict())
            composites.append(composite.to_dict())
            continue
        if df is None:
            signal = map_technical_signals(ticker, company_name, config.get("mode", "shadow"), ohlcv, [], config)
            composite = compute_technical_composite(signal, config)
            signals.append(signal.to_dict())
            composites.append(composite.to_dict())
            warnings.extend(f"{ticker}: {message}" for message in ohlcv.errors)
            continue
        indicator_result = compute_ta_indicators(df, config, ticker)
        ticker_indicators = indicator_result.get("records", [])
        indicators.extend(ticker_indicators)
        errors.extend(f"{ticker}: {message}" for message in indicator_result.get("errors", []) if message)
        signal = map_technical_signals(ticker, company_name, config.get("mode", "shadow"), ohlcv, ticker_indicators, config)
        composite = compute_technical_composite(signal, config)
        signals.append(signal.to_dict())
        composites.append(composite.to_dict())
    summary = _summary(config, generated_at, candidates, ta_available, ta_version, indicators, signals, composites, warnings, errors)
    return {
        "generated_at": generated_at,
        "technical_system_name": config.get("technical_system_name", "alphahunter_m18_ta_integration"),
        "enabled": bool(config.get("enabled", True)),
        "mode": config.get("mode", "shadow"),
        "ta_available": ta_available,
        "ta_version": ta_version,
        "provider_calls_made": 0,
        "fmp_calls_made": 0,
        "fmp_calls_avoided": True,
        "local_only_mode": True,
        "indicators": indicators,
        "signals": signals,
        "composites": composites,
        "summary": summary,
        "warnings": warnings,
        "errors": errors,
    }


def _summary(
    config: dict[str, Any],
    generated_at: str,
    candidates: list[dict[str, Any]],
    ta_available: bool,
    ta_version: str | None,
    indicators: list[dict[str, Any]],
    signals: list[dict[str, Any]],
    composites: list[dict[str, Any]],
    warnings: list[str],
    errors: list[str],
) -> dict[str, Any]:
    labels = [item.get("technical_confirmation_label") for item in composites]
    return {
        "generated_at": generated_at,
        "technical_system_name": config.get("technical_system_name", "alphahunter_m18_ta_integration"),
        "enabled": bool(config.get("enabled", True)),
        "mode": config.get("mode", "shadow"),
        "ta_available": ta_available,
        "ta_version": ta_version,
        "provider_calls_made": 0,
        "fmp_calls_made": 0,
        "fmp_calls_avoided": True,
        "local_only_mode": True,
        "candidates_requested": len(candidates),
        "candidates_processed": len(signals),
        "insufficient_history_count": sum(1 for item in composites if item.get("insufficient_data")),
        "indicator_error_count": len([item for item in indicators if item.get("error")]) + len(errors),
        "strong_technical_confirmation_count": labels.count("Strong Technical Confirmation"),
        "positive_technical_confirmation_count": labels.count("Positive Technical Confirmation"),
        "mixed_technical_setup_count": labels.count("Mixed Technical Setup"),
        "weak_technical_setup_count": labels.count("Weak Technical Setup"),
        "overextended_risk_count": labels.count("Overextended Risk"),
        "deterioration_risk_count": labels.count("Deterioration Risk"),
        "strong_clean_confirmation_count": sum(
            1
            for item in composites
            if item.get("technical_confirmation_label") == "Strong Technical Confirmation"
            and item.get("technical_confirmation_subtype") == "Clean"
        ),
        "positive_with_risk_count": sum(
            1
            for item in composites
            if item.get("technical_confirmation_label") == "Positive Technical Confirmation"
            and item.get("technical_confirmation_subtype") == "With Risk"
        ),
        "technical_conflict_count": sum(1 for item in composites if item.get("technical_conflict_count", 0)),
        "technical_unavailable_count": labels.count("Technical Indicators Unavailable"),
        "warnings": warnings,
        "errors": errors,
    }


def _unavailable_signal(generated_at: str, ticker: str, company_name: str, config: dict[str, Any], ohlcv: Any, reason: str) -> TechnicalSignalRecord:
    return TechnicalSignalRecord(
        ticker=ticker,
        company_name=company_name,
        generated_at=generated_at,
        mode=config.get("mode", "shadow"),
        price_history_days=getattr(ohlcv, "price_history_days", 0),
        price_data_freshness=getattr(ohlcv, "freshness_status", "unknown"),
        technical_risks=["technical_indicators_unavailable"],
        indicator_errors=[reason],
        notes=[reason],
    )


def _unavailable_composite(ticker: str, company_name: str, days: int) -> TechnicalCompositeRecord:
    return TechnicalCompositeRecord(
        ticker=ticker,
        company_name=company_name,
        technical_confirmation_label="Technical Indicators Unavailable",
        technical_signal_summary="Technical indicators unavailable: install ta==0.11.0",
        insufficient_data=False,
        price_history_days=days,
        top_negative_technical_factors=["technical_indicators_unavailable"],
    )


def _ticker(candidate: dict[str, Any]) -> str:
    return str(candidate.get("ticker") or candidate.get("symbol") or "").strip().upper()


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
