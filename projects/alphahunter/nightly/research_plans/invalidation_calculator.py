"""Research invalidation level calculations."""

from __future__ import annotations

from typing import Any

from .research_plan_types import EntryZone, InvalidationLevel, PriceLevelContext, SetupClassification


def calculate_invalidation(levels: PriceLevelContext, entry: EntryZone, setup: SetupClassification, technical: dict[str, Any], config: dict[str, Any]) -> InvalidationLevel:
    decimals = int(config.get("price_levels", {}).get("round_price_decimals", 2))
    atr = levels.atr_14 or 0
    mid = entry.ideal_entry_mid
    low = entry.ideal_entry_low
    if atr <= 0 or mid is None or low is None:
        return InvalidationLevel(invalidation_reason="Invalidation unavailable because entry or ATR is missing.", warnings=["Invalidation unavailable."])
    if setup.setup_type == "Deterioration Review":
        trigger = _first_below(levels.current_price, [levels.sma_50, levels.recent_swing_low, levels.donchian_low, levels.nearest_support])
        return InvalidationLevel(
            invalidation_level=_r(trigger or mid - 1.5 * atr, decimals),
            invalidation_reason="Deterioration trigger for research review, not an order instruction.",
        )
    overextended = setup.setup_type in {"Pullback Setup", "Technical Overextension"} or "Overextended" in str(technical.get("technical_confirmation_label") or "")
    multiple = float(config.get("invalidation_rules", {}).get("overextended_atr_multiple" if overextended else "default_atr_multiple", 1.5))
    support = _first_below(mid, [levels.recent_swing_low, levels.sma_50, levels.donchian_low, levels.bollinger_low, levels.nearest_support])
    fallback = mid - multiple * atr
    selected = support if support is not None else fallback
    invalidation = selected - float(config.get("invalidation_rules", {}).get("support_buffer_atr", 0.25)) * atr
    if invalidation >= low:
        invalidation = fallback
    if invalidation >= low:
        invalidation = low - 0.25 * atr
    rounded_invalidation = _r(invalidation, decimals)
    if rounded_invalidation >= low:
        rounded_invalidation = round(low - (10 ** -decimals), decimals)
    result = InvalidationLevel(
        invalidation_level=rounded_invalidation,
        invalidation_reason="Research invalidation uses nearby support plus an ATR buffer.",
    )
    risk_range_atr = (mid - invalidation) / atr if atr else 0
    if risk_range_atr > float(config.get("invalidation_rules", {}).get("wide_risk_range_threshold_atr", 3.0)):
        result.risk_warning = "wide_risk_range"
        result.warnings.append("Risk range is wide relative to ATR.")
    return result


def _first_below(anchor: float | None, values: list[float | None]) -> float | None:
    clean = sorted({value for value in values if value is not None and anchor is not None and value < anchor}, reverse=True)
    return clean[0] if clean else None


def _r(value: Any, decimals: int) -> float:
    return round(float(value), decimals)
