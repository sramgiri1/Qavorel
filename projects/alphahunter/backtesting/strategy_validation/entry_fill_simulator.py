"""Limit-style entry fill simulator."""

from __future__ import annotations

from typing import Any


def simulate_entry_fill(plan: dict[str, Any], bars: list[dict[str, Any]]) -> dict[str, Any]:
    low = _float(plan.get("ideal_entry_low"))
    high = _float(plan.get("ideal_entry_high"))
    if low is None or high is None:
        return {"filled": False, "reason": "missing_entry_zone"}
    for idx, bar in enumerate(bars):
        bar_low = _float(bar.get("low"))
        bar_high = _float(bar.get("high"))
        if bar_low is not None and bar_high is not None and bar_low <= high and bar_high >= low:
            return {"filled": True, "fill_index": idx, "fill_price": round((low + high) / 2, 2), "fill_date": bar.get("date")}
    return {"filled": False, "reason": "entry_zone_not_touched"}


def _float(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None

