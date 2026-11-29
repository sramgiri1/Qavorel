"""Entry-zone calculations for research plan cards."""

from __future__ import annotations

from typing import Any

from .research_plan_types import EntryZone, PriceLevelContext, SetupClassification


def calculate_entry_zone(levels: PriceLevelContext, setup: SetupClassification, technical: dict[str, Any], config: dict[str, Any]) -> EntryZone:
    decimals = int(config.get("price_levels", {}).get("round_price_decimals", 2))
    atr = levels.atr_14 or 0
    current = levels.current_price
    if not current or atr <= 0:
        return EntryZone(entry_note="Entry zone unavailable because current price or ATR is missing.", warnings=["Entry zone unavailable."])
    setup_type = setup.setup_type
    entry_rules = config.get("entry_rules", {})
    if setup_type == "Breakout Watch" and entry_rules.get("allow_breakout_entry", True) and levels.nearest_resistance:
        trigger = levels.nearest_resistance + float(entry_rules.get("breakout_buffer_atr", 0.10)) * atr
        low = trigger
        high = trigger + float(entry_rules.get("entry_zone_width_atr", 0.50)) * atr
        style = "Breakout Entry"
        note = "Research entry zone is above nearest resistance."
    elif setup_type in {"Pullback Setup", "Technical Overextension"} and entry_rules.get("allow_pullback_entry", True):
        support = _support(levels) or current - float(entry_rules.get("pullback_zone_atr", 1.00)) * atr
        low = support - 0.25 * atr
        high = support + 0.50 * atr
        trigger = high
        style = "Pullback Entry"
        note = "Research entry zone waits for a pullback toward support."
    elif setup_type == "Retest Setup" and entry_rules.get("allow_retest_entry", True):
        retest = levels.donchian_high or levels.high_20d or levels.nearest_resistance or current
        low = retest - float(entry_rules.get("retest_zone_width_atr", 0.25)) * atr
        high = retest + float(entry_rules.get("retest_zone_width_atr", 0.25)) * atr
        trigger = high
        style = "Retest Entry"
        note = "Research entry zone uses a retest around the breakout level."
    else:
        low = current - 0.50 * atr
        high = current + 0.25 * atr
        trigger = high
        style = "Balanced Entry"
        note = "Research entry zone uses a balanced ATR band around current price."
    zone = EntryZone(
        ideal_entry_low=_r(low, decimals),
        ideal_entry_high=_r(high, decimals),
        ideal_entry_mid=_r((low + high) / 2, decimals),
        entry_style=style,
        entry_note=note,
        trigger_price=_r(trigger, decimals),
    )
    if zone.ideal_entry_high is not None and current > zone.ideal_entry_high:
        zone.warnings.append("Current price is above the preferred entry zone.")
    elif zone.ideal_entry_low is not None and zone.ideal_entry_high is not None and zone.ideal_entry_low <= current <= zone.ideal_entry_high:
        zone.warnings.append("Current price is inside the preferred entry zone.")
    return zone


def _support(levels: PriceLevelContext) -> float | None:
    for value in (levels.sma_20, levels.vwap, levels.bollinger_mid, levels.low_20d, levels.recent_swing_low, levels.nearest_support):
        if value is not None and levels.current_price is not None and value < levels.current_price:
            return value
    return levels.nearest_support


def _r(value: Any, decimals: int) -> float:
    return round(float(value), decimals)

