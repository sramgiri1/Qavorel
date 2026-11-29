"""Technical target calculations for research plan cards."""

from __future__ import annotations

from typing import Any

from .research_plan_types import EntryZone, InvalidationLevel, PriceLevelContext, SetupClassification, TargetLevels


def calculate_targets(levels: PriceLevelContext, entry: EntryZone, invalidation: InvalidationLevel, setup: SetupClassification, config: dict[str, Any]) -> TargetLevels:
    decimals = int(config.get("price_levels", {}).get("round_price_decimals", 2))
    mid = entry.ideal_entry_mid
    inv = invalidation.invalidation_level
    if setup.setup_type == "Deterioration Review":
        recovery = _first_above(levels.current_price, [levels.sma_20, levels.nearest_resistance, levels.recent_swing_high, levels.high_20d])
        deterioration = _first_below(levels.current_price, [levels.sma_50, levels.recent_swing_low, levels.donchian_low, levels.nearest_support])
        return TargetLevels(
            recovery_trigger=_r(recovery, decimals),
            deterioration_trigger=_r(deterioration, decimals),
            downside_watch_level=_r(_first_below(deterioration, [levels.low_20d, levels.low_50d, levels.low_52w]) or deterioration, decimals),
            target_methodology="Sell Review uses recovery and deterioration review levels instead of upside target levels.",
        )
    if mid is None or inv is None:
        return TargetLevels(target_methodology="Targets unavailable because entry or invalidation is missing.", warnings=["Targets unavailable."])
    risk = mid - inv
    if risk <= 0:
        return TargetLevels(target_methodology="Targets unavailable because risk per share is not positive.", warnings=["Invalid risk per share."])
    rules = config.get("target_rules", {})
    r1 = mid + float(rules.get("target_1_r_multiple", 1.0)) * risk
    r2 = mid + float(rules.get("target_2_r_multiple", 2.0)) * risk
    r3 = mid + float(rules.get("stretch_target_r_multiple", 3.0)) * risk
    resistances = sorted(
        {value for value in [levels.nearest_resistance, levels.bollinger_high, levels.donchian_high, levels.high_20d, levels.high_50d, levels.high_52w, levels.recent_swing_high] if value is not None and value > mid}
    )
    if rules.get("prefer_resistance_targets", True):
        if resistances:
            r1 = max(r1, resistances[0])
        above_r1 = [value for value in resistances if value > r1]
        if above_r1:
            r2 = max(r2, above_r1[0])
        above_r2 = [value for value in resistances if value > r2]
        if above_r2:
            r3 = max(r3, above_r2[-1] if rules.get("use_52_week_high_if_available", True) else above_r2[0])
    r2 = max(r2, r1 + 0.01)
    r3 = max(r3, r2)
    return TargetLevels(
        target_1=_r(r1, decimals),
        target_2=_r(r2, decimals),
        stretch_target=_r(r3, decimals),
        target_methodology="Targets use ATR-based R multiples and nearby technical resistance when available.",
    )


def _first_above(anchor: float | None, values: list[float | None]) -> float | None:
    clean = sorted({value for value in values if value is not None and anchor is not None and value > anchor})
    return clean[0] if clean else None


def _first_below(anchor: float | None, values: list[float | None]) -> float | None:
    clean = sorted({value for value in values if value is not None and anchor is not None and value < anchor}, reverse=True)
    return clean[0] if clean else None


def _r(value: Any, decimals: int) -> float | None:
    return None if value is None else round(float(value), decimals)
