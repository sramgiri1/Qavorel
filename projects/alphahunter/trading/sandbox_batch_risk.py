"""Cumulative sandbox batch risk accounting."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

from projects.alphahunter.broker.etrade.etrade_config import load_etrade_config
from projects.alphahunter.trading.sandbox_paper_ledger import _read_ledger_events_unlocked, ledger_lock
from projects.alphahunter.trading.trade_config import load_trade_config


def load_sandbox_risk_config() -> dict[str, Any]:
    try:
        config = load_trade_config()
    except Exception:
        try:
            broker = load_etrade_config()
            config = {"limits": broker.get("limits", {}), "trade_quality_gate": broker.get("trade_quality_gate", {})}
        except Exception:
            from projects.alphahunter.trading.trade_config import DEFAULT_TRADE_CONFIG

            config = dict(DEFAULT_TRADE_CONFIG)
    return _ensure_sandbox_limits(config)


def _ensure_sandbox_limits(config: dict[str, Any]) -> dict[str, Any]:
    limits = dict(config.get("limits") or {})
    if limits.get("sandbox_max_new_positions_per_day") in {None, ""}:
        limits["sandbox_max_new_positions_per_day"] = 5
    config = {**config, "limits": limits}
    return config


def trading_session_date() -> str:
    try:
        return datetime.now(ZoneInfo("America/New_York")).date().isoformat()
    except Exception:
        return datetime.now(timezone.utc).date().isoformat()


def _event_session_date(stamp: str) -> str | None:
    if not stamp:
        return None
    try:
        parsed = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(ZoneInfo("America/New_York")).date().isoformat()
    except Exception:
        return stamp[:10] if len(stamp) >= 10 else None


class LedgerUsageError(RuntimeError):
    """Raised when sandbox daily usage cannot be read for a placement run."""


def daily_sandbox_usage(*, today: str | None = None, fail_closed: bool = False) -> dict[str, Any]:
    day = today or trading_session_date()
    notional = 0.0
    new_positions = 0
    tickers: set[str] = set()
    try:
        with ledger_lock(exclusive=False):
            events = _read_ledger_events_unlocked()
    except Exception as exc:
        if fail_closed:
            raise LedgerUsageError(f"Sandbox ledger usage could not be read: {type(exc).__name__}: {exc}") from exc
        events = []
    for event in events:
        if str(event.get("action") or "").upper() != "BUY":
            continue
        stamp = str(event.get("placed_at") or event.get("created_at") or "")
        if _event_session_date(stamp) != day:
            continue
        place_status = str(event.get("place_status") or "")
        if place_status and place_status not in {"succeeded"}:
            continue
        qty = _number(event.get("filled_quantity") if event.get("filled_quantity") not in {None, ""} else event.get("quantity"))
        price = _number(event.get("average_fill_price") if event.get("average_fill_price") not in {None, ""} else event.get("limit_price"))
        event_notional = _number(event.get("position_notional"))
        if event_notional is None and qty is not None and price is not None:
            event_notional = qty * price
        notional += float(event_notional or 0.0)
        ticker = str(event.get("ticker") or "").upper()
        if ticker and ticker not in tickers:
            tickers.add(ticker)
            new_positions += 1
    return {"date": day, "daily_notional_used": round(notional, 2), "new_positions_today": new_positions, "tickers": sorted(tickers)}


def remaining_batch_slots(
    *,
    new_positions_today: int,
    remaining_candidates: int,
    config: dict[str, Any] | None = None,
    max_orders: int | None = None,
    orders_placed_this_run: int = 0,
) -> int:
    limits = (config or {}).get("limits", config or {})
    max_new = limits.get("sandbox_max_new_positions_per_day")
    if max_new in {None, ""}:
        max_new = 5
    unused_daily_slots = max(0, int(max_new) - int(new_positions_today or 0))
    unused_run_slots = unused_daily_slots if max_orders in {None, ""} else max(0, int(max_orders) - int(orders_placed_this_run or 0))
    return max(0, min(unused_daily_slots, unused_run_slots, max(0, int(remaining_candidates or 0))))


def spread_order_notional_cap(
    *,
    daily_notional_used: float,
    remaining_slots: int,
    config: dict[str, Any] | None = None,
) -> float | None:
    """Split remaining daily budget across remaining batch slots without raising caps."""
    limits = (config or {}).get("limits", config or {})
    max_single = _number(limits.get("max_single_order_notional"))
    max_daily = _number(limits.get("max_daily_order_notional"))
    remaining_daily = None
    if max_daily is not None:
        remaining_daily = max(0.0, float(max_daily) - float(daily_notional_used or 0.0))
    slots = max(1, int(remaining_slots or 1))
    spread = None if remaining_daily is None else remaining_daily / slots
    caps = [value for value in (max_single, spread) if value is not None]
    if not caps:
        return None
    return round(min(caps), 2)


def one_share_fits_hard_caps(
    *,
    price: float,
    daily_notional_used: float,
    config: dict[str, Any] | None = None,
) -> bool:
    limits = (config or {}).get("limits", config or {})
    max_single = _number(limits.get("max_single_order_notional"))
    max_daily = _number(limits.get("max_daily_order_notional"))
    if price <= 0:
        return False
    if max_single is not None and price > float(max_single) + 0.001:
        return False
    if max_daily is not None and float(daily_notional_used or 0.0) + price > float(max_daily) + 0.001:
        return False
    return True


def batch_limit_blockers(
    *,
    notional: float,
    daily_notional_used: float,
    new_positions_today: int,
    config: dict[str, Any] | None = None,
) -> list[str]:
    limits = (config or {}).get("limits", config or {})
    failed: list[str] = []
    max_daily = _number(limits.get("max_daily_order_notional"))
    max_new = limits.get("sandbox_max_new_positions_per_day")
    if max_new in {None, ""}:
        max_new = 5
    max_single = _number(limits.get("max_single_order_notional"))
    if max_single is not None and notional > float(max_single) + 0.001:
        failed.append("max_single_order_notional")
    if max_daily is not None and daily_notional_used + notional > float(max_daily) + 0.001:
        failed.append("max_daily_order_notional")
    if max_new not in {None, ""} and new_positions_today >= int(max_new):
        failed.append("max_new_positions_per_day")
    return failed


def _number(value: Any) -> float | None:
    try:
        if value in {None, ""}:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None
