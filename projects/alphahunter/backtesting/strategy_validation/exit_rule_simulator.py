"""Target/invalidation exit simulator with conservative gap-aware fills."""

from __future__ import annotations

from typing import Any


def simulate_exit(
    plan: dict[str, Any],
    bars: list[dict[str, Any]],
    *,
    start_index: int = 0,
    slippage_bps: float | None = None,
    commission_per_trade: float | None = None,
    entry_price: float | None = None,
) -> dict[str, Any]:
    target_1 = _float(plan.get("target_1"))
    target_2 = _float(plan.get("target_2"))
    invalidation = _float(plan.get("invalidation_level") or plan.get("invalidation"))
    entry = entry_price if entry_price is not None else _float(plan.get("fill_price") or plan.get("ideal_entry_mid") or plan.get("current_price"))
    if entry is None or target_1 is None or target_2 is None or invalidation is None:
        return {"completed": False, "reason": "missing_exit_levels"}
    risk = entry - invalidation
    if risk <= 0:
        return {"completed": False, "reason": "invalid_risk"}
    slip = float(slippage_bps if slippage_bps is not None else plan.get("slippage_bps") or 0)
    commission = float(commission_per_trade if commission_per_trade is not None else plan.get("commission_per_trade") or plan.get("transaction_cost") or 0)
    for idx, bar in enumerate(bars[start_index + 1 :], start=start_index + 1):
        gap_exit = _gap_exit(bar, invalidation, target_1, target_2)
        if gap_exit:
            outcome, raw_price = gap_exit
            fill = _apply_sell_slippage(raw_price, slip)
            r_multiple = round((fill - entry) / risk, 4)
            return {
                "completed": True,
                "exit_index": idx,
                "exit_date": bar.get("date"),
                "outcome": outcome,
                "exit_price": round(fill, 4),
                "raw_exit_price": round(raw_price, 4),
                "r_multiple": r_multiple,
                "commission": commission,
                "gap_aware": True,
            }
        low = _float(bar.get("low"))
        high = _float(bar.get("high"))
        if low is not None and low <= invalidation:
            fill = _apply_sell_slippage(invalidation, slip)
            return {
                "completed": True,
                "exit_index": idx,
                "exit_date": bar.get("date"),
                "outcome": "invalidation",
                "exit_price": round(fill, 4),
                "r_multiple": round((fill - entry) / risk, 4),
                "commission": commission,
                "gap_aware": True,
            }
        if high is not None and high >= target_2:
            fill = _apply_sell_slippage(target_2, slip)
            return {
                "completed": True,
                "exit_index": idx,
                "exit_date": bar.get("date"),
                "outcome": "target_2",
                "exit_price": round(fill, 4),
                "r_multiple": round((fill - entry) / risk, 4),
                "commission": commission,
                "gap_aware": True,
            }
        if high is not None and high >= target_1:
            fill = _apply_sell_slippage(target_1, slip)
            return {
                "completed": True,
                "exit_index": idx,
                "exit_date": bar.get("date"),
                "outcome": "target_1",
                "exit_price": round(fill, 4),
                "r_multiple": round((fill - entry) / risk, 4),
                "commission": commission,
                "gap_aware": True,
            }
    return {"completed": False, "reason": "horizon_unresolved"}


def _gap_exit(bar: dict[str, Any], invalidation: float, target_1: float, target_2: float) -> tuple[str, float] | None:
    bar_open = _float(bar.get("open"))
    if bar_open is None:
        return None
    if bar_open <= invalidation:
        return "invalidation", bar_open
    if bar_open >= target_2:
        return "target_2", bar_open
    if bar_open >= target_1:
        return "target_1", bar_open
    return None


def _apply_sell_slippage(price: float, slippage_bps: float) -> float:
    return price * (1.0 - float(slippage_bps) / 10000.0)


def _float(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None
