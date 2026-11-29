"""Build a single-ticker Qavorel setup plan."""

from __future__ import annotations

from typing import Any

from .ticker_reward_risk_validation import classify_setup_variant, validate_reward_risk


REQUIRED_TECHNICAL_FIELDS = ["current_price", "atr_14", "recent_swing_high", "recent_swing_low"]


def build_setup_plan(technical: dict[str, Any], volume: dict[str, Any], relative_strength: dict[str, Any]) -> dict[str, Any]:
    missing = [field for field in REQUIRED_TECHNICAL_FIELDS if technical.get(field) is None]
    if technical.get("status") != "available":
        missing.append("technical_indicators")
    if missing:
        return {
            "setup_type": "no-clean-setup",
            "readiness_status": "Setup Not Available",
            "plan_status": "unavailable",
            "plan_source": "not generated",
            "missing_fields": sorted(set(missing)),
            "warnings": ["Setup levels are hidden because required OHLCV/technical fields are missing."],
        }
    current = float(technical["current_price"])
    atr = float(technical["atr_14"])
    swing_high = float(technical["recent_swing_high"])
    swing_low = float(technical["recent_swing_low"])
    sma20 = _number(technical.get("sma_20"))
    sma50 = _number(technical.get("sma_50"))
    sma200 = _number(technical.get("sma_200"))
    trend = str(technical.get("trend_regime_label") or "mixed")
    setup_type = "continuation" if trend in {"uptrend", "constructive"} else "reversal" if trend == "downtrend" else "base-building"
    support_candidates = [value for value in [swing_low, sma20, sma50] if value is not None and value < current]
    support = max(support_candidates) if support_candidates else max(swing_low, current - atr)
    entry_low = max(0.01, support - atr * 0.2)
    entry_high = min(current + atr * 0.15, support + atr * 0.9)
    breakout_trigger = max(swing_high + atr * 0.1, current + atr * 0.5)
    invalidation = max(0.01, min(swing_low, entry_low - atr * 0.75))
    target_1 = max(breakout_trigger + atr * 1.0, current + atr * 1.8)
    target_2 = max(target_1 + atr * 1.4, current + atr * 3.2)
    entry_mid = (entry_low + entry_high) / 2
    tactical_invalidation = round(max(0.01, entry_low - atr * 0.75), 4)
    rr_entry = _rr(target_1, entry_mid, tactical_invalidation)
    rr_current = _rr(target_1, current, tactical_invalidation)
    readiness = _readiness(current, entry_low, entry_high, breakout_trigger, invalidation, sma50)
    warnings = []
    invalidation_distance = current - invalidation
    invalidation_distance_pct = round((invalidation_distance / current) * 100, 2) if current > 0 else None
    invalidation_distance_atr = round(invalidation_distance / atr, 2) if atr > 0 else None
    structural_only = bool(invalidation_distance_pct is not None and invalidation_distance_pct > 20)
    tactical_distance = current - tactical_invalidation
    tactical_distance_pct = round((tactical_distance / current) * 100, 2) if current > 0 else None
    tactical_distance_atr = round(tactical_distance / atr, 2) if atr > 0 else None
    tactical_available = bool(
        tactical_invalidation > 0
        and tactical_invalidation < current
        and tactical_distance_pct is not None
        and tactical_distance_pct <= 12
        and (tactical_distance_atr is None or tactical_distance_atr <= 4)
    )
    if structural_only and not tactical_available:
        tactical_invalidation = None
        warnings.append("Invalidation is structural and too wide for a tactical entry stop.")
        rr_entry = _rr(target_1, entry_mid, invalidation)
        rr_current = _rr(target_1, current, invalidation)
    elif structural_only and tactical_available:
        warnings.append("Structural invalidation remains research context; tactical stop candidate is available for setup R/R.")
    if rr_current is not None and rr_current < 1.5:
        warnings.append("Current reward/risk is below preferred threshold.")
    if sma200 is not None and current < sma200:
        warnings.append("Price is below 200-day SMA; trend risk is elevated.")
    plan = {
        "setup_type": setup_type,
        "readiness_status": readiness,
        "current_price": round(current, 4),
        "ideal_entry_low": round(entry_low, 4),
        "ideal_entry_high": round(entry_high, 4),
        "breakout_trigger": round(breakout_trigger, 4),
        "breakout_trigger_raw": round(breakout_trigger, 4),
        "breakout_trigger_display": f"{breakout_trigger:.2f}",
        "pullback_zone": f"{entry_low:.2f}-{entry_high:.2f}",
        "target_1": round(target_1, 4),
        "target_2": round(target_2, 4),
        "invalidation_level": round(invalidation, 4),
        "tactical_invalidation": tactical_invalidation,
        "structural_invalidation": round(invalidation, 4),
        "structural_invalidation_type": "structural" if structural_only else "swing",
        "invalidation_type": "structural" if structural_only and not tactical_available else "tactical",
        "invalidation_distance_pct": invalidation_distance_pct,
        "invalidation_distance_atr": invalidation_distance_atr,
        "stop_realism_label": "Structural invalidation only; tactical stop not available" if structural_only and not tactical_available else "Tactical stop candidate available",
        "risk_action_impact": "Analysis only until a tighter risk definition forms." if (structural_only and not tactical_available) else "Weak R/R caveat: entry-zone edge requires manual review and stronger confirmation." if rr_current is not None and rr_current < 1.5 else "Risk definition supports setup review.",
        "reward_risk_from_entry": rr_entry,
        "reward_risk_from_current": rr_current,
        "reward_risk_basis": "structural_invalidation" if structural_only and not tactical_available else "tactical_stop",
        "time_horizon": "2-6 weeks",
        "activation_trigger": _activation(readiness, breakout_trigger, entry_low, entry_high),
        "atr_check_label": "ATR stop realistic" if atr / current < 0.08 else "ATR elevated",
        "volume_confirmation_label": volume.get("volume_confirmation_label") or "volume unavailable",
        "relative_strength_label": relative_strength.get("relative_strength_label") or "unknown",
        "plan_source": "generated from fresh OHLCV technical analysis",
        "plan_status": "complete",
        "missing_fields": [],
        "warnings": warnings,
    }
    active_variant, entry_basis, variant_action, variant_warning = classify_setup_variant(plan)
    plan["active_setup_variant"] = active_variant
    plan["active_entry_basis"] = entry_basis
    plan["setup_variant_action"] = variant_action
    plan["setup_variant_warning"] = variant_warning
    if entry_basis == "entry_zone_high_edge":
        plan["readiness_status"] = variant_action
    plan["reward_risk_status"] = "Weak R/R" if rr_current is not None and rr_current < 1.5 else "R/R acceptable"
    rr_validation = validate_reward_risk(plan)
    plan["setup_variant_rr_table"] = rr_validation.setup_variant_rr_table
    plan["reward_risk_validation_status"] = rr_validation.status
    if rr_validation.calculation_errors:
        plan.setdefault("warnings", []).extend(rr_validation.calculation_errors)
    return plan


def _readiness(current: float, entry_low: float, entry_high: float, breakout: float, invalidation: float, sma50: float | None) -> str:
    if current <= invalidation:
        return "Invalidated"
    if entry_low <= current <= entry_high:
        return "Entry Zone Active"
    if current >= breakout:
        return "Entry Ready"
    if sma50 is not None and current > sma50 * 1.12:
        return "Extended / Chasing"
    if current > entry_high:
        return "Wait for Pullback"
    return "Trigger Pending"


def _activation(readiness: str, breakout: float, entry_low: float, entry_high: float) -> str:
    breakout_display = f"{breakout:.2f}"
    if readiness == "Entry Zone Active":
        return f"price remains inside {entry_low:.2f}-{entry_high:.2f} entry zone"
    if readiness == "Entry Ready":
        return f"breakout above {breakout_display} is active"
    return f"watch pullback into {entry_low:.2f}-{entry_high:.2f} or breakout above {breakout_display}"


def _rr(target: float, entry: float, invalidation: float) -> float | None:
    risk = entry - invalidation
    reward = target - entry
    if risk <= 0 or reward <= 0:
        return None
    return round(reward / risk, 2)


def _number(value: Any) -> float | None:
    try:
        if value is None:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None
