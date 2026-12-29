"""Build local-only AlphaHunter research plan cards."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.reporting.copy_labels import humanize_signal

from ..config import resolve_path
from .atr_realism import apply_atr_realism
from .entry_zone_calculator import calculate_entry_zone
from .invalidation_calculator import calculate_invalidation
from .plan_actionability import apply_plan_actionability
from .plan_math_validator import apply_plan_math_guardrails, build_quality_payload, build_validation_payload
from .price_history_loader import load_price_history_bundle
from .price_level_engine import calculate_price_levels
from .relative_strength import apply_relative_strength
from .research_setup_quality import apply_beginner_sections, build_research_setup_quality_payload
from .research_plan_types import ResearchPlanCard
from .reward_risk_matrix import apply_reward_risk_matrix, reward_risk_bullets
from .risk_reward_calculator import calculate_risk_reward
from .setup_classifier import classify_setup
from .target_calculator import calculate_targets
from .volume_confirmation import apply_volume_confirmation
from .thesis_builder import (
    assign_time_horizon,
    build_main_risk_bullets,
    build_next_check_bullets,
    build_research_invalidation_bullets,
    build_technical_readout_bullets,
    build_thesis_bullets,
)


def build_research_plans(config: dict[str, Any]) -> dict[str, Any]:
    generated_at = _utc_now()
    inputs = config.get("input_files", {})
    directional_payload = _load_json(resolve_path(inputs.get("directional_signals_json", "")))
    signals = _rows(directional_payload, "signals")
    technical_payload = _load_json(resolve_path(inputs.get("technical_signals_json", "")))
    technical_by_ticker = _technical_by_ticker(technical_payload)
    sector_by_ticker = _sector_by_ticker(_load_json(resolve_path(inputs.get("sector_watchlists_json", ""))))
    freshness_by_ticker = _freshness_by_ticker(_load_json(resolve_path(inputs.get("freshness_json", ""))))
    catalysts_by_ticker = _catalysts_by_ticker(_load_json(resolve_path(inputs.get("news_catalysts_json", ""))))
    warnings: list[str] = []
    errors: list[str] = []
    cards: list[dict[str, Any]] = []
    for signal in signals:
        ticker = _ticker(signal)
        if not ticker:
            continue
        signal_name = str(signal.get("signal") or "").upper()
        if signal_name in set(config.get("plan_generation", {}).get("skip_signals", ["DATA_BLOCKED"])):
            cards.append(_skipped_card(generated_at, signal, "data_blocked"))
            continue
        if signal_name in set(config.get("plan_generation", {}).get("risk_only_for_signals", ["AVOID"])):
            cards.append(_risk_only_card(generated_at, signal))
            continue
        if signal_name not in set(config.get("plan_generation", {}).get("generate_for_signals", [])):
            continue
        technical = technical_by_ticker.get(ticker, {})
        if signal_name == "WATCH" and technical.get("technical_confirmation_label") not in {"Strong Technical Confirmation", "Positive Technical Confirmation", "Overextended Risk"}:
            if not technical:
                continue
        if signal_name == "NEEDS_REVIEW" and (signal.get("brain_v2_score") or 0) < 65 and technical.get("technical_confirmation_label") != "Strong Technical Confirmation":
            continue
        card = _build_card(generated_at, signal, technical, sector_by_ticker.get(ticker, {}), catalysts_by_ticker.get(ticker, {}), freshness_by_ticker.get(ticker, {}), config)
        warnings.extend(f"{ticker}: {item}" for item in card.get("warnings", []))
        errors.extend(f"{ticker}: {item}" for item in card.get("errors", []))
        cards.append(card)
    summary = _summary(generated_at, config, signals, cards, warnings, errors)
    validation = build_validation_payload(cards, generated_at)
    quality = build_quality_payload(cards, generated_at)
    setup_quality = build_research_setup_quality_payload(cards, generated_at)
    summary["research_setup_quality_status"] = setup_quality.get("status")
    return {
        "generated_at": generated_at,
        "research_plan_system_name": config.get("research_plan_system_name", "alphahunter_m19f_research_plan_cards"),
        "enabled": bool(config.get("enabled", True)),
        "mode": config.get("mode", "local_outputs_only"),
        "provider_calls_made": 0,
        "fmp_calls_made": 0,
        "local_only_mode": True,
        "cards": cards,
        "summary": summary,
        "validation": validation,
        "quality": quality,
        "research_setup_quality": setup_quality,
        "warnings": warnings,
        "errors": errors,
    }


def _build_card(
    generated_at: str,
    signal: dict[str, Any],
    technical: dict[str, Any],
    sector: dict[str, Any],
    catalyst: dict[str, Any],
    freshness: dict[str, Any],
    config: dict[str, Any],
) -> dict[str, Any]:
    ticker = _ticker(signal)
    bundle = load_price_history_bundle(ticker, signal, config)
    levels = calculate_price_levels(bundle, config)
    if levels.blocked:
        return apply_plan_math_guardrails(ResearchPlanCard(
            ticker=ticker,
            company_name=str(signal.get("company_name") or ""),
            generated_at=generated_at,
            plan_status="stale" if "stale" in levels.block_reason.lower() else "unavailable",
            signal=str(signal.get("signal") or ""),
            signal_display=humanize_signal(signal.get("signal")),
            current_price=bundle.latest_price,
            price_date=bundle.latest_date,
            price_freshness="fresh" if bundle.is_fresh else "stale",
            price_history_days=bundle.price_history_days,
            source_paths=_source_paths(config),
            warnings=bundle.warnings + levels.warnings,
            errors=bundle.errors + levels.errors + ([levels.block_reason] if levels.block_reason else []),
        ).to_dict(), levels.atr_14, config)
    setup = classify_setup(signal, technical, sector, catalyst, freshness)
    entry = calculate_entry_zone(levels, setup, technical, config)
    invalidation = calculate_invalidation(levels, entry, setup, technical, config)
    targets = calculate_targets(levels, entry, invalidation, setup, config)
    reward = calculate_risk_reward(entry, invalidation, targets)
    warnings = bundle.warnings + levels.warnings + entry.warnings + invalidation.warnings + targets.warnings + reward.warnings
    card = ResearchPlanCard(
        ticker=ticker,
        company_name=str(signal.get("company_name") or ""),
        generated_at=generated_at,
        plan_status="generated",
        signal=str(signal.get("signal") or ""),
        signal_display=humanize_signal(signal.get("signal")),
        setup_type=setup.setup_type,
        setup_family=setup.setup_family,
        setup_stage=setup.setup_stage,
        setup_actionability=setup.setup_actionability,
        setup_type_reason=setup.setup_type_reason,
        setup_quality_score=setup.setup_quality_score,
        current_price=levels.current_price,
        price_date=bundle.latest_date,
        price_freshness="fresh" if bundle.is_fresh else "stale",
        price_history_days=bundle.price_history_days,
        ideal_entry_low=entry.ideal_entry_low,
        ideal_entry_high=entry.ideal_entry_high,
        ideal_entry_mid=entry.ideal_entry_mid,
        entry_style=entry.entry_style,
        entry_note=entry.entry_note,
        trigger_price=entry.trigger_price,
        target_1=targets.target_1,
        target_2=targets.target_2,
        stretch_target=targets.stretch_target,
        target_methodology=targets.target_methodology,
        recovery_trigger=targets.recovery_trigger,
        deterioration_trigger=targets.deterioration_trigger,
        downside_watch_level=targets.downside_watch_level,
        invalidation_level=invalidation.invalidation_level,
        invalidation_reason=invalidation.invalidation_reason,
        risk_per_share=reward.risk_per_share,
        reward_risk_target_1=reward.reward_risk_target_1,
        reward_risk_target_2=reward.reward_risk_target_2,
        reward_risk_stretch=reward.reward_risk_stretch,
        time_horizon=assign_time_horizon(setup, signal),
        thesis_headline=_thesis_headline(signal, setup, technical),
        thesis_confidence=_thesis_confidence(signal, technical),
        thesis_bullets=build_thesis_bullets(signal, setup, technical, sector),
        technical_readout_bullets=build_technical_readout_bullets(technical, levels),
        main_risk_bullets=build_main_risk_bullets(signal, technical, bundle),
        research_invalidation_bullets=build_research_invalidation_bullets(signal, setup),
        next_check_bullets=build_next_check_bullets(signal, technical),
        catalyst_context=catalyst,
        technical_context=technical,
        freshness_context=freshness,
        source_paths=_source_paths(config),
        warnings=warnings,
    )
    enriched = apply_plan_math_guardrails(card.to_dict(), levels.atr_14, config)
    enriched = apply_atr_realism(enriched, levels.atr_14, levels.atr_percent)
    enriched = apply_volume_confirmation(enriched, technical, bundle.records)
    enriched = apply_relative_strength(enriched, bundle.records, sector, config)
    enriched = apply_reward_risk_matrix(enriched)
    enriched["reward_risk_bullets"] = reward_risk_bullets(enriched)
    enriched = apply_plan_actionability(enriched)
    enriched = apply_beginner_sections(enriched)
    extra_warnings = list(enriched.get("atr_warnings") or []) + list(enriched.get("volume_confirmation_warnings") or []) + list(enriched.get("missing_benchmark_warnings") or [])
    if extra_warnings:
        enriched["warnings"] = _dedupe(list(enriched.get("warnings") or []) + extra_warnings)
    return enriched


def _risk_only_card(generated_at: str, signal: dict[str, Any]) -> dict[str, Any]:
    return apply_plan_math_guardrails(ResearchPlanCard(
        ticker=_ticker(signal),
        company_name=str(signal.get("company_name") or ""),
        generated_at=generated_at,
        plan_status="risk_only",
        signal=str(signal.get("signal") or ""),
        signal_display=humanize_signal(signal.get("signal")),
        setup_type="Risk Review",
        thesis_bullets=["No entry plan generated.", "Severe blocker requires manual review."],
        main_risk_bullets=[str(item) for item in signal.get("severe_blockers", [])[:4]] or ["Severe blocker present."],
        source_paths={},
    ).to_dict(), None, {})


def _skipped_card(generated_at: str, signal: dict[str, Any], status: str) -> dict[str, Any]:
    return apply_plan_math_guardrails(ResearchPlanCard(
        ticker=_ticker(signal),
        company_name=str(signal.get("company_name") or ""),
        generated_at=generated_at,
        plan_status=status,
        signal=str(signal.get("signal") or ""),
        signal_display=humanize_signal(signal.get("signal")),
        setup_type="Data-Limited Watch",
        errors=["No research plan generated for this signal status."],
    ).to_dict(), None, {})


def _summary(generated_at: str, config: dict[str, Any], signals: list[dict[str, Any]], cards: list[dict[str, Any]], warnings: list[str], errors: list[str]) -> dict[str, Any]:
    generated = [card for card in cards if card.get("plan_status") == "generated"]
    rr_values = [float(card.get("reward_risk_target_2")) for card in generated if card.get("reward_risk_target_2") is not None]
    return {
        "generated_at": generated_at,
        "research_plan_system_name": config.get("research_plan_system_name", "alphahunter_m19f_research_plan_cards"),
        "enabled": bool(config.get("enabled", True)),
        "mode": config.get("mode", "local_outputs_only"),
        "provider_calls_made": 0,
        "fmp_calls_made": 0,
        "local_only_mode": True,
        "candidates_requested": len(signals),
        "plans_generated": len(generated),
        "plans_unavailable": sum(1 for card in cards if card.get("plan_status") == "unavailable"),
        "stale_plans": sum(1 for card in cards if card.get("plan_status") == "stale"),
        "risk_only_cards": sum(1 for card in cards if card.get("plan_status") == "risk_only"),
        "buy_plan_count": sum(1 for card in generated if card.get("signal") in {"BUY", "STRONG_BUY"}),
        "watch_plan_count": sum(1 for card in generated if card.get("signal") == "WATCH"),
        "sell_review_plan_count": sum(1 for card in generated if card.get("signal") == "SELL_REVIEW"),
        "needs_review_plan_count": sum(1 for card in generated if card.get("signal") == "NEEDS_REVIEW"),
        "average_reward_risk_target_2": round(sum(rr_values) / len(rr_values), 2) if rr_values else None,
        "warning_count": len(warnings),
        "error_count": len(errors),
        "invalid_plan_count": sum(1 for card in cards if card.get("plan_status") == "invalid"),
        "valid_with_warnings_count": sum(1 for card in cards if card.get("plan_validation_status") == "valid_with_warnings"),
        "research_setup_quality_status": "failed" if any(card.get("plan_status") == "invalid" for card in cards) else "generated",
        "warnings": warnings[:50],
        "errors": errors[:50],
    }


def _thesis_headline(signal: dict[str, Any], setup: Any, technical: dict[str, Any]) -> str:
    directional = str(signal.get("signal") or "").upper()
    if directional in {"BUY", "STRONG_BUY"}:
        return "Positive setup with defined research levels."
    if directional == "SELL_REVIEW":
        return "Deterioration review with recovery and risk levels."
    if "Overextended" in str(technical.get("technical_confirmation_label") or "") or setup.setup_type in {"Pullback Setup", "Technical Overextension"}:
        return "Constructive setup, but timing depends on a pullback."
    if directional == "WATCH":
        return "Watchlist setup awaiting stronger confirmation."
    if directional == "NEEDS_REVIEW":
        return "Mixed setup requiring manual review."
    return "Monitoring setup only."


def _thesis_confidence(signal: dict[str, Any], technical: dict[str, Any]) -> str:
    confidence = signal.get("confidence")
    try:
        if confidence is not None:
            value = float(confidence)
            if value >= 0.75:
                return "Higher"
            if value >= 0.6:
                return "Moderate"
    except (TypeError, ValueError):
        pass
    if "Strong" in str(technical.get("technical_confirmation_label") or ""):
        return "Moderate"
    return "Limited"


def _technical_by_ticker(payload: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(payload, dict):
        return {}
    composites = {str(row.get("ticker", "")).upper(): dict(row) for row in payload.get("composites", []) if isinstance(row, dict)}
    signals = {str(row.get("ticker", "")).upper(): dict(row) for row in payload.get("signals", []) if isinstance(row, dict)}
    result: dict[str, dict[str, Any]] = {}
    for ticker in set(composites) | set(signals):
        result[ticker] = {**signals.get(ticker, {}), **composites.get(ticker, {})}
    return result


def _sector_by_ticker(payload: Any) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    if not isinstance(payload, dict):
        return result
    for sector in payload.get("sectors", []):
        if not isinstance(sector, dict):
            continue
        for item in sector.get("items", []):
            if isinstance(item, dict) and item.get("ticker"):
                result[str(item["ticker"]).upper()] = {**item, "sector_group": sector.get("sector_group")}
    return result


def _freshness_by_ticker(payload: Any) -> dict[str, dict[str, Any]]:
    rows = payload.get("candidate_freshness", []) if isinstance(payload, dict) else []
    return {str(row.get("ticker", "")).upper(): row for row in rows if isinstance(row, dict) and row.get("ticker")}


def _catalysts_by_ticker(payload: Any) -> dict[str, dict[str, Any]]:
    rows = payload.get("catalysts", []) if isinstance(payload, dict) else payload if isinstance(payload, list) else []
    result: dict[str, dict[str, Any]] = {}
    for row in rows if isinstance(rows, list) else []:
        if isinstance(row, dict) and row.get("ticker"):
            result.setdefault(str(row["ticker"]).upper(), {"catalysts": []})["catalysts"].append(row)
    return result


def _source_paths(config: dict[str, Any]) -> dict[str, str]:
    return {key: str(value) for key, value in config.get("input_files", {}).items() if isinstance(value, str)}


def _rows(payload: Any, key: str) -> list[dict[str, Any]]:
    if isinstance(payload, dict) and isinstance(payload.get(key), list):
        return [row for row in payload[key] if isinstance(row, dict)]
    if isinstance(payload, list):
        return [row for row in payload if isinstance(row, dict)]
    return []


def _load_json(path: Path) -> Any:
    if not path or not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _ticker(row: dict[str, Any]) -> str:
    return str(row.get("ticker") or row.get("symbol") or "").strip().upper()


def _dedupe(values: list[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        text = str(value).strip()
        if text and text not in seen:
            result.append(text)
            seen.add(text)
    return result


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
