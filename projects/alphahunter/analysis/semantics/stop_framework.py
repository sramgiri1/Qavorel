"""Timeframe-aware stop classification."""

from __future__ import annotations

from typing import Any

from .decision_types import StopFramework, StopLevel


DEFAULT_RISK_CONFIG = {
    "max_tactical_stop_distance_pct": 12.0,
    "warn_structural_stop_distance_pct": 20.0,
    "max_tactical_stop_atr": 4.0,
}


def build_stop_framework(candidate: dict[str, Any], *, config: dict[str, Any] | None = None) -> StopFramework:
    cfg = {**DEFAULT_RISK_CONFIG, **((config or {}).get("risk_framework", {}) if isinstance(config, dict) else {})}
    current = _num(_pick(candidate, "current_price", "final_quote_price", "last_price"))
    atr = _num(_pick(candidate, "atr_14", "atr", "average_true_range"))
    invalidation = _num(_pick(candidate, "invalidation_level", "invalidation", "structural_invalidation"))
    entry_low = _num(_pick(candidate, "ideal_entry_low", "entry_low"))
    swing_low = _num(_pick(candidate, "recent_swing_low", "swing_low"))
    tactical_existing = _num(_pick(candidate, "tactical_invalidation", "tactical_stop", "stop_loss"))

    unavailable = StopLevel("unavailable", source="not generated", realism_label="Unavailable")
    warnings: list[str] = []
    structural = unavailable
    tactical = unavailable
    swing = unavailable
    thesis = StopLevel("thesis_invalidation", None, "company thesis/manual review", "thesis", None, None, False, "Thesis invalidation is not a swing stop.")

    if current is None or current <= 0:
        return StopFramework(tactical, swing, structural, thesis, warnings=["Stop framework unavailable because current price is missing."], errors=["current_price_missing"])

    if invalidation is not None and invalidation > 0 and invalidation < current:
        inv_stop = _stop("swing_invalidation", invalidation, "setup invalidation", current, atr, timeframe="swing")
        if _is_structural(inv_stop, cfg):
            inv_stop.stop_type = "structural_invalidation"
            inv_stop.valid_for_execution = False
            inv_stop.realism_label = "Not realistic for swing trade"
            inv_stop.warnings.append("Invalidation is structural; do not use it as tactical swing risk.")
            structural = inv_stop
            warnings.extend(inv_stop.warnings)
        else:
            inv_stop.valid_for_execution = True
            inv_stop.realism_label = "Valid swing invalidation"
            swing = inv_stop

    tactical_candidates = [tactical_existing]
    if entry_low is not None and atr is not None:
        tactical_candidates.append(entry_low - atr * 0.75)
    if swing_low is not None and atr is not None:
        tactical_candidates.append(swing_low - atr * 0.25)
    if swing.stop_type == "swing_invalidation":
        tactical_candidates.append(swing.level)
    for value in tactical_candidates:
        if value is None or value <= 0 or value >= current:
            continue
        candidate_stop = _stop("tactical_stop", value, "nearby support/ATR", current, atr, timeframe="swing")
        if _is_tactical(candidate_stop, cfg):
            candidate_stop.valid_for_execution = True
            candidate_stop.realism_label = "Tactical stop candidate available"
            tactical = candidate_stop
            break
    if tactical.stop_type == "unavailable" and structural.stop_type == "structural_invalidation":
        warnings.append("Tactical stop unavailable; structural invalidation cannot support swing execution.")
    primary = "tactical_stop" if tactical.valid_for_execution else "swing_invalidation" if swing.valid_for_execution else "unavailable"
    return StopFramework(tactical, swing, structural, thesis, primary_execution_stop_type=primary, warnings=warnings)


def _stop(stop_type: str, level: float, source: str, current: float, atr: float | None, *, timeframe: str) -> StopLevel:
    distance = current - level
    pct = round((distance / current) * 100, 2) if current else None
    atr_dist = round(distance / atr, 2) if atr and atr > 0 else None
    return StopLevel(stop_type, round(level, 4), source, timeframe, pct, atr_dist, False, "Needs validation")


def _is_structural(stop: StopLevel, cfg: dict[str, Any]) -> bool:
    pct = stop.distance_from_current_pct
    atr = stop.distance_from_current_atr
    return bool((pct is not None and pct > float(cfg["warn_structural_stop_distance_pct"])) or (atr is not None and atr > float(cfg["max_tactical_stop_atr"])))


def _is_tactical(stop: StopLevel, cfg: dict[str, Any]) -> bool:
    pct = stop.distance_from_current_pct
    atr = stop.distance_from_current_atr
    if pct is None:
        return False
    if pct > float(cfg["max_tactical_stop_distance_pct"]):
        return False
    if atr is not None and atr > float(cfg["max_tactical_stop_atr"]):
        return False
    if atr is not None and atr < 0.35:
        stop.warnings.append("Tactical stop may be inside normal noise.")
    return True


def _pick(data: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        if data.get(key) is not None:
            return data.get(key)
    return None


def _num(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None
