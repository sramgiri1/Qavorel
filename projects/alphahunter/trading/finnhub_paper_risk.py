"""Daily usage accounting for the Finnhub paper ledger."""

from __future__ import annotations

from typing import Any
from zoneinfo import ZoneInfo
from datetime import datetime, timezone

from projects.alphahunter.trading.finnhub_paper_config import load_finnhub_paper_config
from projects.alphahunter.trading.finnhub_paper_ledger import PaperLedgerError, read_ledger_events
from projects.alphahunter.trading.sandbox_batch_risk import remaining_batch_slots, spread_order_notional_cap


def trading_session_date() -> str:
    try:
        return datetime.now(ZoneInfo("America/New_York")).date().isoformat()
    except Exception:
        return datetime.now(timezone.utc).date().isoformat()


def daily_paper_usage(*, today: str | None = None, fail_closed: bool = False) -> dict[str, Any]:
    day = today or trading_session_date()
    notional = 0.0
    new_positions = 0
    tickers: set[str] = set()
    try:
        events = read_ledger_events(fail_closed=True)
    except Exception as exc:
        if fail_closed:
            raise PaperLedgerError(f"Finnhub paper ledger usage could not be read: {type(exc).__name__}: {exc}") from exc
        events = []
    for event in events:
        if str(event.get("action") or "").upper() != "BUY":
            continue
        stamp = str(event.get("placed_at") or event.get("created_at") or "")
        if _event_session_date(stamp) != day:
            continue
        if str(event.get("place_status") or "succeeded") not in {"succeeded", ""}:
            continue
        qty = _number(event.get("filled_quantity") if event.get("filled_quantity") not in {None, ""} else event.get("quantity"))
        price = _number(event.get("average_fill_price") if event.get("average_fill_price") not in {None, ""} else event.get("fill_price"))
        event_notional = _number(event.get("position_notional"))
        if event_notional is None and qty is not None and price is not None:
            event_notional = qty * price
        notional += float(event_notional or 0.0)
        ticker = str(event.get("ticker") or "").upper()
        if ticker and ticker not in tickers:
            tickers.add(ticker)
            new_positions += 1
    return {"date": day, "daily_notional_used": round(notional, 2), "new_positions_today": new_positions, "tickers": sorted(tickers)}


def paper_risk_config() -> dict[str, Any]:
    return load_finnhub_paper_config()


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


def _number(value: Any) -> float | None:
    try:
        if value in {None, ""}:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


__all__ = [
    "daily_paper_usage",
    "paper_risk_config",
    "remaining_batch_slots",
    "spread_order_notional_cap",
    "trading_session_date",
]
