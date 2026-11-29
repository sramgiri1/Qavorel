"""Build complete Emerging Leader research cards from saved local data."""

from __future__ import annotations

from collections import Counter
from typing import Any

from .accumulation_scoring import score_accumulation
from .base_formation import analyze_base_formation
from .emerging_score import composite_emerging_score, relative_strength_for
from .emerging_types import EmergingLeaderCandidate
from .emerging_universe import number, price_history_from_core
from .fundamental_acceleration import score_fundamental_acceleration
from .pre_breakout_levels import build_pre_breakout_levels
from .theme_strength import catalyst_count_for, map_theme, theme_strength


def build_emerging_candidate(
    row: dict[str, Any],
    *,
    all_rows: list[dict[str, Any]],
    theme_counts: Counter[str],
    plan: dict[str, Any] | None = None,
    signal: dict[str, Any] | None = None,
    technical: dict[str, Any] | None = None,
    freshness: dict[str, Any] | None = None,
    catalysts: list[dict[str, Any]] | None = None,
    config: dict[str, Any] | None = None,
) -> EmergingLeaderCandidate:
    config = config or {}
    ticker = str(row.get("ticker") or "").upper()
    history = price_history_from_core(row)
    completion_reasons: list[str] = []
    if not history:
        completion_reasons.append("missing_local_price_history")
    signal_value = str((signal or {}).get("signal") or (plan or {}).get("signal") or "WATCH").upper()
    if signal_value in {"DATA_BLOCKED", "AVOID"}:
        completion_reasons.append("blocked_signal")
    freshness_status = str((freshness or {}).get("price_freshness") or (freshness or {}).get("freshness_status") or "saved provider data")
    if "stale critical" in freshness_status.lower():
        completion_reasons.append("stale_critical_price")
    base = analyze_base_formation(history)
    if base.get("completion_reason"):
        completion_reasons.append(str(base["completion_reason"]))
    levels = build_pre_breakout_levels(history, base)
    completion_reasons.extend(levels.get("completion_reasons", []))
    technical_score = number((technical or {}).get("technical_composite_score")) or number(row.get("technical_volume_score")) or 50.0
    catalyst_count = catalyst_count_for(row, catalysts or [])
    theme_payload = theme_strength(row, theme_counts, technical_score, catalyst_count=catalyst_count)
    fundamental = score_fundamental_acceleration(row)
    accumulation = score_accumulation(history)
    relative = relative_strength_for(row, all_rows)
    risk_penalty = _risk_penalty(base, accumulation, relative, completion_reasons)
    scoring_parts = {
        "theme_strength": theme_payload.get("theme_strength_score", 0),
        "relative_strength": relative.get("relative_strength_score", 0),
        "base_formation": base.get("base_quality_score", 0),
        "accumulation": accumulation.get("accumulation_score", 0),
        "fundamental_acceleration": fundamental.get("fundamental_acceleration_score", 0),
        "technical_setup": technical_score,
        "catalyst_context": 70.0 if catalyst_count else 45.0,
        "data_quality": number(row.get("data_reliability_score")) or 65.0,
    }
    score = composite_emerging_score(scoring_parts, config.get("scoring_weights") if isinstance(config.get("scoring_weights"), dict) else {}, risk_penalty=risk_penalty)
    complete = _complete(levels, base, accumulation, relative, completion_reasons)
    early_stage = _early_stage_warning(base)
    setup_type = _setup_type(base, accumulation, relative)
    stage = _stage_label(base, setup_type)
    candidate = EmergingLeaderCandidate(
        rank=None,
        ticker=ticker,
        company_name=str(row.get("company_name") or (plan or {}).get("company_name") or ""),
        sector=str(row.get("sector") or (plan or {}).get("sector") or "Unknown"),
        industry=str(row.get("industry") or ""),
        sp500_member=bool(row.get("sp500_member", True)),
        core50_member=bool(row.get("selected") or row.get("core50_member") or row.get("core_watchlist_score")),
        current_price=levels.get("current_price"),
        market_cap=number(row.get("market_cap")),
        average_dollar_volume_20d=_average_dollar_volume(history),
        theme=str(theme_payload.get("theme") or map_theme(row)),
        theme_strength_score=float(theme_payload.get("theme_strength_score") or 0),
        emerging_score=score,
        pre_breakout_stage=stage,
        setup_type=setup_type,
        setup_family="breakout",
        base_type=str(base.get("base_type") or "No clean base"),
        base_days=int(base.get("base_days") or 0),
        base_quality_score=float(base.get("base_quality_score") or 0),
        early_stage_warning=early_stage,
        breakout_level=levels.get("breakout_level") or base.get("breakout_level"),
        distance_to_breakout_pct=levels.get("distance_to_breakout_pct") if levels.get("distance_to_breakout_pct") is not None else base.get("distance_to_breakout_pct"),
        ideal_entry_low=levels.get("ideal_entry_low"),
        ideal_entry_high=levels.get("ideal_entry_high"),
        ideal_entry_mid=levels.get("ideal_entry_mid"),
        entry_zone=str(levels.get("entry_zone") or ""),
        trigger_price=levels.get("trigger_price"),
        target_1=levels.get("target_1"),
        target_2=levels.get("target_2"),
        stretch_target=levels.get("stretch_target"),
        target_2_status=str(levels.get("target_2_status") or "unknown"),
        target_2_distance_atr=levels.get("target_2_distance_atr"),
        stretch_target_status=str(levels.get("stretch_target_status") or "unknown"),
        invalidation_level=levels.get("invalidation_level"),
        invalidation=levels.get("invalidation"),
        reward_risk_from_entry=levels.get("reward_risk_from_entry"),
        reward_risk_from_current=levels.get("reward_risk_from_current"),
        reward_risk=str(levels.get("reward_risk") or ""),
        time_horizon=str(levels.get("time_horizon") or "Manual timing review"),
        activation_trigger=str(levels.get("activation_trigger") or ""),
        activation_trigger_bullets=levels.get("activation_trigger_bullets", []),
        review_signals=levels.get("review_signals", []),
        atr_check=str(levels.get("atr_check") or "Unknown"),
        atr_check_score=float(levels.get("atr_check_score") or 0),
        atr_check_bullets=levels.get("atr_check_bullets", []),
        volume_confirmation=str(accumulation.get("volume_confirmation") or "Unknown"),
        accumulation_label=str(accumulation.get("accumulation_label") or "Unknown"),
        accumulation_score=float(accumulation.get("accumulation_score") or 0),
        accumulation_bullets=accumulation.get("accumulation_bullets", []),
        relative_strength=str(relative.get("relative_strength") or "Benchmark unavailable"),
        relative_strength_score=float(relative.get("relative_strength_score") or 0),
        relative_strength_bullets=relative.get("relative_strength_bullets", []),
        fundamental_acceleration_label=str(fundamental.get("fundamental_acceleration_label") or "Unknown"),
        fundamental_acceleration_score=float(fundamental.get("fundamental_acceleration_score") or 0),
        catalyst_context="Saved catalyst context available" if catalyst_count else "Catalyst data unavailable",
        catalyst_context_score=70.0 if catalyst_count else 45.0,
        thesis_bullets=_thesis(base, accumulation, relative, levels),
        why_emerging_bullets=_why_emerging(theme_payload, base, accumulation, relative),
        caution_bullets=_cautions(base, levels, relative),
        next_check_bullets=_next_checks(levels, accumulation),
        completion_status="complete" if complete else "incomplete",
        completion_reasons=[] if complete else _dedupe(completion_reasons or _missing_reasons(levels, base, accumulation, relative)),
        data_freshness=freshness_status,
        provider_calls_made=0,
        fmp_calls_made=0,
        source_paths={"provider_cache": str((row.get("source_paths") or {}).get("provider_cache") or "")},
    )
    return candidate


def _setup_type(base: dict[str, Any], accumulation: dict[str, Any], relative: dict[str, Any]) -> str:
    stage = str(base.get("pre_breakout_stage") or "")
    base_score = number(base.get("base_quality_score")) or 0.0
    if base_score < 40:
        if str(accumulation.get("accumulation_label") or "").startswith(("Strong", "Positive")):
            return "Early-stage Accumulation"
        return "Theme / Momentum Watch"
    if stage == "Breakout trigger pending":
        return "Breakout Trigger Pending"
    if stage == "Tight consolidation":
        return "Tight Consolidation"
    if str(accumulation.get("accumulation_label") or "").startswith(("Strong", "Positive")):
        return "Accumulation Setup"
    relative_label = str(relative.get("relative_strength") or "")
    if relative_label == "Leader" or relative_label.startswith(("Outperforming", "Peer-relative", "Mixed")):
        return "Relative Strength Leader"
    if stage == "Early accumulation":
        return "Early Reversal Watch"
    return "Pre-Breakout Base"


def _stage_label(base: dict[str, Any], setup_type: str) -> str:
    base_score = number(base.get("base_quality_score")) or 0.0
    if base_score < 40:
        return "Early-stage accumulation" if setup_type == "Early-stage Accumulation" else "Theme / Momentum Watch"
    if base_score < 60 and str(base.get("pre_breakout_stage") or "") in {"Base forming", "Tight consolidation"}:
        return "Early base / forming"
    return str(base.get("pre_breakout_stage") or "Watch only")


def _early_stage_warning(base: dict[str, Any]) -> bool:
    return (number(base.get("base_quality_score")) or 0.0) < 40.0


def _complete(levels: dict[str, Any], base: dict[str, Any], accumulation: dict[str, Any], relative: dict[str, Any], reasons: list[str]) -> bool:
    required = [
        levels.get("current_price"),
        levels.get("breakout_level"),
        levels.get("distance_to_breakout_pct"),
        levels.get("ideal_entry_low"),
        levels.get("ideal_entry_high"),
        levels.get("trigger_price"),
        levels.get("target_1"),
        levels.get("target_2"),
        levels.get("invalidation_level"),
        levels.get("reward_risk_from_entry"),
        levels.get("time_horizon"),
        levels.get("activation_trigger"),
        levels.get("review_signals"),
        levels.get("atr_check"),
        accumulation.get("accumulation_label"),
        relative.get("relative_strength"),
        base.get("base_quality_score"),
    ]
    if any(_missing(value) for value in required):
        return False
    if reasons:
        return False
    if str(levels.get("atr_check")) in {"Unknown", "Invalid Geometry"}:
        return False
    if str(levels.get("atr_check")) == "Target Too Stretched":
        return False
    if str(levels.get("target_2_status") or "") == "too_stretched":
        return False
    base_score = number(base.get("base_quality_score")) or 0.0
    if base_score < 40:
        accumulation_score = number(accumulation.get("accumulation_score")) or 0.0
        relative_score = number(relative.get("relative_strength_score")) or 0.0
        if accumulation_score < 68 or relative_score < 65:
            return False
    if number(levels.get("target_1")) is None or number(levels.get("target_2")) is None:
        return False
    if (number(levels.get("target_2")) or 0) <= (number(levels.get("target_1")) or 0):
        return False
    if (number(levels.get("invalidation_level")) or 0) >= (number(levels.get("ideal_entry_low")) or 0):
        return False
    return True


def _missing_reasons(levels: dict[str, Any], base: dict[str, Any], accumulation: dict[str, Any], relative: dict[str, Any]) -> list[str]:
    checks = {
        "missing_current_price": levels.get("current_price"),
        "missing_breakout_level": levels.get("breakout_level") or base.get("breakout_level"),
        "missing_entry_zone": levels.get("ideal_entry_low"),
        "missing_trigger_price": levels.get("trigger_price"),
        "missing_targets": levels.get("target_1") and levels.get("target_2"),
        "missing_invalidation": levels.get("invalidation_level"),
        "missing_reward_risk": levels.get("reward_risk_from_entry"),
        "missing_time_horizon": levels.get("time_horizon"),
        "missing_activation_trigger": levels.get("activation_trigger"),
        "missing_review_signals": levels.get("review_signals"),
        "missing_atr_check": levels.get("atr_check"),
        "missing_accumulation": accumulation.get("accumulation_label"),
        "missing_relative_strength": relative.get("relative_strength"),
    }
    return [key for key, value in checks.items() if _missing(value)]


def _risk_penalty(base: dict[str, Any], accumulation: dict[str, Any], relative: dict[str, Any], reasons: list[str]) -> float:
    penalty = 0.0
    distance = number(base.get("distance_to_breakout_pct"))
    if distance is not None and distance > 12:
        penalty += 12.0
    if str(accumulation.get("accumulation_label") or "") == "Distribution risk":
        penalty += 18.0
    if str(relative.get("relative_strength") or "") == "Lagging":
        penalty += 15.0
    penalty += min(20.0, len(reasons) * 5.0)
    return penalty


def _thesis(base: dict[str, Any], accumulation: dict[str, Any], relative: dict[str, Any], levels: dict[str, Any]) -> list[str]:
    bullets = [
        f"Stage is {str(base.get('pre_breakout_stage') or 'base forming').lower()} below a defined breakout level.",
        f"Base quality is {float(base.get('base_quality_score') or 0):.1f}/100.",
        f"Accumulation is {str(accumulation.get('accumulation_label') or 'unknown').lower()}.",
        f"Relative strength is {str(relative.get('relative_strength') or 'benchmark unavailable').lower()}.",
    ]
    if levels.get("distance_to_breakout_pct") is not None:
        bullets.append(f"Price is {float(levels['distance_to_breakout_pct']):.1f}% from breakout.")
    if (number(base.get("base_quality_score")) or 0.0) < 40:
        bullets.append("Base formation is early-stage rather than a clean pre-breakout base.")
    return bullets[:5]


def _why_emerging(theme: dict[str, Any], base: dict[str, Any], accumulation: dict[str, Any], relative: dict[str, Any]) -> list[str]:
    return [
        f"Theme strength score is {float(theme.get('theme_strength_score') or 0):.1f}/100.",
        f"Base formation score is {float(base.get('base_quality_score') or 0):.1f}/100.",
        f"Accumulation score is {float(accumulation.get('accumulation_score') or 0):.1f}/100.",
        f"Relative strength score is {float(relative.get('relative_strength_score') or 0):.1f}/100.",
    ]


def _cautions(base: dict[str, Any], levels: dict[str, Any], relative: dict[str, Any]) -> list[str]:
    bullets = ["This is a watch-first discovery candidate, not an automatic trade."]
    if (number(base.get("base_quality_score")) or 0.0) < 40:
        bullets.append("Base score is below 40, so this is labeled early-stage.")
    if str(base.get("pre_breakout_stage") or "") not in {"Breakout trigger pending", "Near breakout"}:
        bullets.append("Setup has not triggered; wait for breakout confirmation.")
    if str(relative.get("relative_strength") or "") == "Benchmark unavailable":
        bullets.append("Benchmark data is unavailable; relative strength was penalized.")
    if levels.get("distance_to_breakout_pct") is not None and float(levels["distance_to_breakout_pct"]) > 8:
        bullets.append("Price remains more than 8% below breakout level.")
    return bullets[:4]


def _next_checks(levels: dict[str, Any], accumulation: dict[str, Any]) -> list[str]:
    breakout = levels.get("breakout_level")
    return [
        f"Watch for a close above ${breakout:.2f}." if isinstance(breakout, (int, float)) else "Watch for a clean breakout level.",
        "Confirm volume is above normal on the trigger day.",
        f"Recheck accumulation: {accumulation.get('accumulation_label') or 'Unknown'}.",
        "Validate fresh price before using plan levels.",
    ]


def _average_dollar_volume(history: list[dict[str, Any]]) -> float | None:
    values: list[float] = []
    for row in history[-20:]:
        close = number(row.get("close"))
        volume = number(row.get("volume"))
        if close is not None and volume is not None:
            values.append(close * volume)
    return round(sum(values) / len(values), 2) if values else None


def _dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value and value not in seen:
            seen.add(value)
            result.append(value)
    return result


def _missing(value: Any) -> bool:
    if isinstance(value, list):
        return not value
    return value in {None, "", "Unknown", "n/a"}
