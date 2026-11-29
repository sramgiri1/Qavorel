"""Target/invalidation exit simulator."""

from __future__ import annotations

from typing import Any


def simulate_exit(plan: dict[str, Any], bars: list[dict[str, Any]], *, start_index: int = 0) -> dict[str, Any]:
    target_1 = _float(plan.get("target_1"))
    target_2 = _float(plan.get("target_2"))
    invalidation = _float(plan.get("invalidation_level"))
    entry = _float(plan.get("ideal_entry_mid"))
    if entry is None or target_1 is None or target_2 is None or invalidation is None:
        return {"completed": False, "reason": "missing_exit_levels"}
    risk = entry - invalidation
    if risk <= 0:
        return {"completed": False, "reason": "invalid_risk"}
    for idx, bar in enumerate(bars[start_index + 1 :], start=start_index + 1):
        low = _float(bar.get("low"))
        high = _float(bar.get("high"))
        if low is not None and low <= invalidation:
            return {"completed": True, "exit_index": idx, "exit_date": bar.get("date"), "outcome": "invalidation", "r_multiple": -1.0}
        if high is not None and high >= target_2:
            return {"completed": True, "exit_index": idx, "exit_date": bar.get("date"), "outcome": "target_2", "r_multiple": round((target_2 - entry) / risk, 2)}
        if high is not None and high >= target_1:
            return {"completed": True, "exit_index": idx, "exit_date": bar.get("date"), "outcome": "target_1", "r_multiple": round((target_1 - entry) / risk, 2)}
    return {"completed": False, "reason": "horizon_unresolved"}


def _float(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None

