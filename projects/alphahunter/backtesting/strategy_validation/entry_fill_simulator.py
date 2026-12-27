"""Limit-style entry fill simulator with plan-date anchoring and conservative fills."""

from __future__ import annotations

from typing import Any


def simulate_entry_fill(
    plan: dict[str, Any],
    bars: list[dict[str, Any]],
    *,
    slippage_bps: float | None = None,
    commission_per_share: float | None = None,
    commission_per_trade: float | None = None,
) -> dict[str, Any]:
    low = _float(plan.get("ideal_entry_low") or plan.get("entry_low"))
    high = _float(plan.get("ideal_entry_high") or plan.get("entry_high"))
    if low is None or high is None:
        return {"filled": False, "reason": "missing_entry_zone"}
    start_index = first_session_index_after_plan(plan, bars)
    if start_index is None:
        return {"filled": False, "reason": "no_session_after_plan_timestamp"}
    slip = float(slippage_bps if slippage_bps is not None else plan.get("slippage_bps") or 0)
    commission_share = float(commission_per_share if commission_per_share is not None else plan.get("commission_per_share") or 0)
    commission_trade = float(commission_per_trade if commission_per_trade is not None else plan.get("commission_per_trade") or plan.get("transaction_cost") or 0)
    for idx in range(start_index, len(bars)):
        bar = bars[idx]
        fill = _conservative_limit_fill(bar, low, high)
        if fill is None:
            continue
        slipped = _apply_buy_slippage(fill, slip)
        costs = commission_trade + commission_share
        return {
            "filled": True,
            "fill_index": idx,
            "fill_price": round(slipped, 4),
            "raw_fill_price": round(fill, 4),
            "fill_date": bar.get("date"),
            "plan_anchor_index": start_index,
            "slippage_bps": slip,
            "commission": round(costs, 4),
            "gap_aware": True,
        }
    return {"filled": False, "reason": "entry_zone_not_touched", "plan_anchor_index": start_index}


def first_session_index_after_plan(plan: dict[str, Any], bars: list[dict[str, Any]]) -> int | None:
    plan_date = _plan_date(plan)
    if plan_date:
        for idx, bar in enumerate(bars):
            bar_date = str(bar.get("date") or "")[:10]
            if bar_date and bar_date > plan_date:
                return idx
        return None
    if len(bars) <= 1:
        return None
    return 1


def _plan_date(plan: dict[str, Any]) -> str | None:
    for key in ("plan_timestamp", "plan_date", "generated_at", "report_date", "as_of", "selection_date"):
        value = plan.get(key)
        if value:
            return str(value)[:10]
    return None


def _conservative_limit_fill(bar: dict[str, Any], low: float, high: float) -> float | None:
    bar_open = _float(bar.get("open"))
    bar_low = _float(bar.get("low"))
    bar_high = _float(bar.get("high"))
    if bar_low is None or bar_high is None:
        return None
    if bar_open is not None and bar_open > high:
        if bar_low <= high:
            return high
        return None
    if bar_open is not None and low <= bar_open <= high:
        return bar_open
    if bar_low <= high and bar_high >= low:
        if bar_open is not None and bar_open < low:
            return low
        return min(high, max(low, (low + high) / 2.0))
    return None


def _apply_buy_slippage(price: float, slippage_bps: float) -> float:
    return price * (1.0 + float(slippage_bps) / 10000.0)


def _float(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None
