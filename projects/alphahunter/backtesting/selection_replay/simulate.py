"""Trade simulation on one continuous price basis."""

from __future__ import annotations

from typing import Any


SLIPPAGE_BPS = 10.0
FEE_BPS = 1.0


def apply_costs(price: float, *, side: str) -> float:
    slip = SLIPPAGE_BPS / 10000.0
    fee = FEE_BPS / 10000.0
    if side == "buy":
        return price * (1.0 + slip + fee)
    return price * (1.0 - slip - fee)


def bars_after(history: list[dict[str, Any]], as_of: str) -> list[dict[str, Any]]:
    return [row for row in history if str(row.get("date") or "") > as_of]


def plan_is_valid(plan: dict[str, Any], entry: float) -> bool:
    stop = _num(plan.get("invalidation_level") or plan.get("invalidation"))
    target = _num(plan.get("target_2") or plan.get("target_1"))
    if stop is None or target is None:
        return False
    return stop < entry < target


def plan_horizon_days(plan: dict[str, Any]) -> int:
    for key in ("review_window_days", "horizon_days"):
        value = plan.get(key)
        try:
            if value not in {None, ""}:
                return max(1, int(value))
        except (TypeError, ValueError):
            pass
    text = str(plan.get("time_horizon") or "")
    digits = [int(part) for part in text.replace("-", " ").split() if part.isdigit()]
    if digits:
        return max(digits)
    return 21


def plan_entry_fill(plan: dict[str, Any], future_bars: list[dict[str, Any]], *, wait_sessions: int = 10) -> dict[str, Any] | None:
    if not future_bars:
        return None
    status = str(plan.get("plan_status") or plan.get("plan_actionability_label") or plan.get("pre_breakout_stage") or "")
    entry_low = _num(plan.get("ideal_entry_low") or plan.get("entry_low"))
    entry_high = _num(plan.get("ideal_entry_high") or plan.get("entry_high"))
    trigger = _num(plan.get("trigger_price") or plan.get("breakout_level"))
    first = future_bars[0]
    open_price = _num(first.get("open")) or _num(first.get("close"))
    if open_price is None:
        return None
    status_l = status.lower()
    if "pullback" in status_l and entry_low is not None and entry_high is not None:
        for bar in future_bars[:wait_sessions]:
            low = _num(bar.get("low"))
            high = _num(bar.get("high"))
            opn = _num(bar.get("open")) or _num(bar.get("close"))
            if low is None or high is None or opn is None:
                continue
            if low <= entry_high and high >= entry_low:
                raw = opn if entry_low <= opn <= entry_high else min(max(opn, entry_low), entry_high)
                return {"date": bar["date"], "price": apply_costs(raw, side="buy"), "raw_price": raw, "rule": "plan_pullback_entry"}
        return None
    if "breakout" in status_l and trigger is not None:
        for bar in future_bars[:wait_sessions]:
            high = _num(bar.get("high"))
            opn = _num(bar.get("open")) or _num(bar.get("close"))
            if high is None or opn is None:
                continue
            if high >= trigger:
                raw = max(opn, trigger)
                return {"date": bar["date"], "price": apply_costs(raw, side="buy"), "raw_price": raw, "rule": "plan_breakout_entry"}
        return None
    return {"date": first["date"], "price": apply_costs(open_price, side="buy"), "raw_price": open_price, "rule": "next_session_open"}


def simulate_trade(
    plan: dict[str, Any],
    history: list[dict[str, Any]],
    *,
    as_of: str,
    horizon_days: int | None = None,
    until_date: str | None = None,
) -> dict[str, Any] | None:
    future = bars_after(history, as_of)
    if until_date:
        future = [row for row in future if str(row.get("date") or "")[:10] <= until_date]
    fill = plan_entry_fill(plan, future)
    if not fill:
        return None
    raw_entry = float(fill["raw_price"])
    if not plan_is_valid(plan, raw_entry):
        reason = "missing_levels" if _num(plan.get("invalidation_level") or plan.get("invalidation")) is None or _num(plan.get("target_2") or plan.get("target_1")) is None else "fill_outside_plan"
        return {"rejected": True, "reject_reason": reason, "ticker": plan.get("ticker"), "signal_date": as_of, "entry_price": raw_entry}
    invalidation = _num(plan.get("invalidation_level") or plan.get("invalidation"))
    target = _num(plan.get("target_2") or plan.get("target_1"))
    horizon = horizon_days if horizon_days is not None else plan_horizon_days(plan)
    hold = 0
    exit_price = None
    exit_date = None
    exit_reason = "horizon"
    started = False
    for bar in future:
        if str(bar.get("date")) < str(fill["date"]):
            continue
        opn = _num(bar.get("open")) or _num(bar.get("close"))
        low = _num(bar.get("low"))
        high = _num(bar.get("high"))
        close = _num(bar.get("close") or bar.get("adjusted_close"))
        if not started:
            started = True
            # Include the entry bar: a same-bar stop or gap through the stop exits immediately.
            if invalidation is not None and opn is not None and opn <= invalidation:
                exit_price = apply_costs(opn, side="sell")
                exit_date = bar["date"]
                exit_reason = "gap_stop"
                break
            if invalidation is not None and low is not None and low <= invalidation:
                exit_price = apply_costs(invalidation, side="sell")
                exit_date = bar["date"]
                exit_reason = "stop"
                break
            if target is not None and high is not None and high >= target:
                exit_price = apply_costs(target, side="sell")
                exit_date = bar["date"]
                exit_reason = "target"
                break
            continue
        hold += 1
        if invalidation is not None and opn is not None and opn <= invalidation:
            exit_price = apply_costs(opn, side="sell")
            exit_date = bar["date"]
            exit_reason = "gap_stop"
            break
        if invalidation is not None and low is not None and low <= invalidation:
            exit_price = apply_costs(invalidation, side="sell")
            exit_date = bar["date"]
            exit_reason = "stop"
            break
        if target is not None and high is not None and high >= target:
            raw = opn if opn is not None and opn >= target else target
            exit_price = apply_costs(raw, side="sell")
            exit_date = bar["date"]
            exit_reason = "target"
            break
        if hold >= horizon and close is not None:
            exit_price = apply_costs(close, side="sell")
            exit_date = bar["date"]
            exit_reason = "horizon"
            break
        if until_date and str(bar.get("date") or "")[:10] >= until_date and close is not None:
            exit_price = apply_costs(close, side="sell")
            exit_date = bar["date"]
            exit_reason = "end_of_window"
            break
    if exit_price is None:
        if not future:
            return None
        last = future[-1]
        close = _num(last.get("close") or last.get("adjusted_close"))
        if close is None:
            return None
        exit_price = apply_costs(close, side="sell")
        exit_date = last["date"]
        exit_reason = "end_of_data"
    ret = exit_price / fill["price"] - 1.0
    return {
        "ticker": plan.get("ticker"),
        "signal_date": as_of,
        "entry_date": fill["date"],
        "exit_date": exit_date,
        "entry_price": round(fill["price"], 4),
        "exit_price": round(exit_price, 4),
        "entry_rule": fill["rule"],
        "exit_reason": exit_reason,
        "return_pct": round(ret, 6),
        "horizon_days": horizon,
        "plan_status": plan.get("plan_status") or plan.get("plan_actionability_label") or plan.get("pre_breakout_stage"),
    }


def _num(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None
