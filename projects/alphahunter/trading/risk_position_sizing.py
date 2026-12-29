"""Risk-per-trade position sizing from equity and stop distance."""

from __future__ import annotations

import math
from typing import Any

from projects.alphahunter.broker.broker_errors import BrokerOrderError


DEFAULT_RISK_PER_TRADE_PCT = 0.01
DEFAULT_ACCOUNT_EQUITY = 50_000.0


def size_position(
    *,
    entry_price: float,
    invalidation: float,
    account_equity: float | None = None,
    risk_per_trade_pct: float | None = None,
    max_symbol_notional: float | None = None,
    max_daily_notional: float | None = None,
    daily_notional_used: float = 0.0,
    max_single_order_notional: float | None = None,
    buying_power: float | None = None,
    quantity_override: int | None = None,
    max_order_notional: float | None = None,
    allow_one_share_within_hard_caps: bool = False,
    hard_max_single_order_notional: float | None = None,
) -> dict[str, Any]:
    if entry_price is None or float(entry_price) <= 0:
        raise BrokerOrderError("Risk-based sizing requires a positive entry price.")
    if invalidation is None or float(invalidation) <= 0:
        raise BrokerOrderError("Risk-based sizing requires a positive invalidation/stop.")
    stop_distance = float(entry_price) - float(invalidation)
    if stop_distance <= 0:
        raise BrokerOrderError("Risk-based sizing requires entry above invalidation.")

    equity = float(account_equity) if account_equity not in {None, ""} else DEFAULT_ACCOUNT_EQUITY
    risk_pct = float(risk_per_trade_pct) if risk_per_trade_pct not in {None, ""} else DEFAULT_RISK_PER_TRADE_PCT
    risk_budget = max(0.0, equity * risk_pct)
    raw_qty = math.floor(risk_budget / stop_distance) if stop_distance else 0
    quantity = int(quantity_override) if quantity_override not in {None, ""} else int(raw_qty)
    if quantity <= 0:
        raise BrokerOrderError("Risk-based sizing produced a non-positive quantity.")

    effective_single = max_single_order_notional
    if max_order_notional not in {None, ""}:
        if effective_single in {None, ""}:
            effective_single = float(max_order_notional)
        else:
            effective_single = min(float(effective_single), float(max_order_notional))
    caps: list[tuple[str, float | None]] = [
        ("max_symbol_position_notional", max_symbol_notional),
        ("max_single_order_notional", effective_single),
        ("buying_power", buying_power),
    ]
    remaining_daily = None
    if max_daily_notional not in {None, ""}:
        remaining_daily = max(0.0, float(max_daily_notional) - float(daily_notional_used or 0.0))
        caps.append(("max_daily_order_notional", remaining_daily))

    clipped_by: list[str] = []
    for name, cap in caps:
        if cap in {None, ""}:
            continue
        max_qty = math.floor(float(cap) / float(entry_price))
        if max_qty < quantity:
            quantity = max(0, int(max_qty))
            clipped_by.append(name)
    if quantity <= 0 and allow_one_share_within_hard_caps and quantity_override in {None, ""}:
        hard_single = hard_max_single_order_notional if hard_max_single_order_notional not in {None, ""} else max_single_order_notional
        one_share_ok = True
        if hard_single not in {None, ""} and float(entry_price) > float(hard_single) + 0.001:
            one_share_ok = False
        if remaining_daily is not None and float(entry_price) > float(remaining_daily) + 0.001:
            one_share_ok = False
        if buying_power not in {None, ""} and float(entry_price) > float(buying_power) + 0.001:
            one_share_ok = False
        if max_symbol_notional not in {None, ""} and float(entry_price) > float(max_symbol_notional) + 0.001:
            one_share_ok = False
        if one_share_ok:
            quantity = 1
            clipped_by.append("one_share_whole_share_rounding")
    if quantity <= 0:
        raise BrokerOrderError("Risk-based sizing was clipped to zero by notional or buying-power caps.")

    notional = round(quantity * float(entry_price), 2)
    return {
        "quantity": quantity,
        "quantity_mode": "fixed_override" if quantity_override not in {None, ""} else "risk_per_trade",
        "entry_price": round(float(entry_price), 4),
        "invalidation": round(float(invalidation), 4),
        "stop_distance": round(stop_distance, 4),
        "account_equity": round(equity, 2),
        "risk_per_trade_pct": risk_pct,
        "risk_budget": round(risk_budget, 2),
        "raw_quantity": int(raw_qty),
        "notional": notional,
        "clipped_by": clipped_by,
        "quantity_override": quantity_override,
    }


def sizing_from_config(
    candidate: dict[str, Any],
    config: dict[str, Any] | None = None,
    *,
    account_equity: float | None = None,
    daily_notional_used: float = 0.0,
    buying_power: float | None = None,
    quantity_override: int | None = None,
    max_order_notional: float | None = None,
    allow_one_share_within_hard_caps: bool = False,
) -> dict[str, Any]:
    cfg = config or {}
    limits = cfg.get("limits", cfg)
    entry = _number(candidate.get("limit_price") or candidate.get("final_quote_price") or candidate.get("current_price"))
    invalidation = _number(candidate.get("invalidation_level") or candidate.get("invalidation"))
    equity = account_equity
    if equity in {None, ""}:
        equity = _number(candidate.get("account_equity") or cfg.get("account_equity") or limits.get("account_equity"))
    hard_single = _number(limits.get("max_single_order_notional"))
    spread_cap = max_order_notional
    if spread_cap in {None, ""}:
        spread_cap = _number(limits.get("sandbox_spread_order_notional") or candidate.get("sandbox_spread_order_notional"))
    return size_position(
        entry_price=float(entry or 0),
        invalidation=float(invalidation or 0),
        account_equity=equity,
        risk_per_trade_pct=_number(limits.get("risk_per_trade_pct") or cfg.get("risk_per_trade_pct")),
        max_symbol_notional=_number(limits.get("max_symbol_position_notional")),
        max_daily_notional=_number(limits.get("max_daily_order_notional")),
        daily_notional_used=daily_notional_used,
        max_single_order_notional=hard_single,
        buying_power=buying_power,
        quantity_override=quantity_override,
        max_order_notional=spread_cap,
        allow_one_share_within_hard_caps=allow_one_share_within_hard_caps or bool(spread_cap not in {None, ""}),
        hard_max_single_order_notional=hard_single,
    )


def _number(value: Any) -> float | None:
    try:
        if value in {None, ""}:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None
