"""Mark, exit, and close Finnhub paper positions."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable

from projects.alphahunter.trading.finnhub_paper_config import apply_slippage, load_finnhub_paper_config
from projects.alphahunter.trading.finnhub_paper_ledger import append_ledger_event, open_positions
from projects.alphahunter.trading.finnhub_paper_risk import trading_session_date
from projects.alphahunter.trading.finnhub_quote_client import fetch_finnhub_quotes
from projects.alphahunter.trading.market_calendar import is_regular_session_open, trading_date_iso
from projects.alphahunter.trading.protective_exits import protective_exit_signal
from projects.alphahunter.trading.same_day_exit_guard import can_exit_position
from projects.alphahunter.trading.trade_types import EmergencyExitRequest, TradeLifecycleState

QuoteFetcher = Callable[[list[str]], dict[str, dict[str, Any]]]


def refresh_and_manage_positions(
    *,
    close_tickers: list[str] | None = None,
    close_all: bool = False,
    apply_exits: bool = True,
    quote_fetcher: QuoteFetcher | None = None,
    now: datetime | None = None,
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    paper = load_finnhub_paper_config(config or {})
    session_open, session_reason = is_regular_session_open(now)
    positions = open_positions(fail_closed=True)
    symbols = [str(pos.get("ticker") or "").upper() for pos in positions]
    fetcher = quote_fetcher or (
        lambda names: fetch_finnhub_quotes(names, now=now, max_age_seconds=float(paper["max_quote_age_seconds"]))
    )
    quotes = fetcher(symbols) if symbols else {}
    marked = []
    exits = []
    requested_close = {str(item).upper() for item in (close_tickers or []) if str(item).strip()}
    if close_all:
        requested_close.update(symbols)
    for position in positions:
        ticker = str(position.get("ticker") or "").upper()
        quote = quotes.get(ticker) or {}
        last = quote.get("last_price")
        mark = {
            "ticker": ticker,
            "quantity": position.get("net_quantity"),
            "entry_price": position.get("average_buy_price"),
            "last_price": last,
            "quote_ok": bool(quote.get("ok")),
            "quote_blockers": list(quote.get("blockers") or []),
            "unrealized_pnl": None,
            "target_1": position.get("target_1"),
            "target_2": position.get("target_2"),
            "invalidation": position.get("invalidation"),
        }
        if last not in {None, ""} and quote.get("ok"):
            qty = int(position.get("net_quantity") or 0)
            mark["unrealized_pnl"] = round(qty * (float(last) - float(position.get("average_buy_price") or 0)), 4)
        marked.append(mark)
        reason = None
        if ticker in requested_close:
            reason = "manual_close"
        elif apply_exits and last not in {None, ""} and quote.get("ok"):
            reason = protective_exit_signal(position, float(last))
        if not reason:
            continue
        exit_row = _maybe_exit(
            position,
            quote=quote,
            reason=reason,
            session_open=session_open,
            session_reason=session_reason,
            paper=paper,
            now=now,
        )
        exits.append(exit_row)
    return {
        "session_open": session_open,
        "session_reason": session_reason,
        "marked_positions": marked,
        "exits": exits,
        "closed_count": sum(1 for item in exits if item.get("status") == "filled"),
        "etrade_called": False,
    }


def _maybe_exit(
    position: dict[str, Any],
    *,
    quote: dict[str, Any],
    reason: str,
    session_open: bool,
    session_reason: str | None,
    paper: dict[str, Any],
    now: datetime | None,
) -> dict[str, Any]:
    ticker = str(position.get("ticker") or "").upper()
    result = {"ticker": ticker, "reason": reason, "status": "blocked", "etrade_called": False}
    if not session_open:
        result["blockers"] = [session_reason or "market_closed"]
        return result
    if not quote.get("ok"):
        result["blockers"] = list(quote.get("blockers") or ["quote_unavailable"])
        return result
    allowed, blockers = _exit_allowed(position, reason=reason, paper=paper, now=now)
    if not allowed:
        result["blockers"] = blockers
        return result
    last = float(quote["last_price"])
    fill_price = apply_slippage(last, side="SELL", slippage_bps=float(paper.get("slippage_bps") or 0))
    quantity = int(position.get("net_quantity") or 0)
    event = append_ledger_event(
        {
            "action": "SELL",
            "ticker": ticker,
            "quantity": quantity,
            "filled_quantity": quantity,
            "fill_price": fill_price,
            "average_fill_price": fill_price,
            "quoted_price": last,
            "slippage_bps": paper.get("slippage_bps"),
            "place_status": "succeeded",
            "fill_status": "filled",
            "exit_reason": reason,
            "quote_provider": "finnhub",
            "quote_timestamp": quote.get("quote_timestamp"),
            "quote_fetched_at": quote.get("fetched_at"),
            "placed_at": _now_iso(now),
            "session_date": trading_session_date() if now is None else trading_date_iso(now),
            "target_1": position.get("target_1"),
            "target_2": position.get("target_2"),
            "invalidation": position.get("invalidation"),
        }
    )
    result.update({"status": "filled", "fill_price": fill_price, "quantity": quantity, "order_id": event.get("qavorel_order_id")})
    return result


def _exit_allowed(
    position: dict[str, Any],
    *,
    reason: str,
    paper: dict[str, Any],
    now: datetime | None,
) -> tuple[bool, list[str]]:
    if reason == "manual_close":
        return True, []
    today = trading_date_iso(now)
    state = TradeLifecycleState(
        ticker=str(position.get("ticker") or "").upper(),
        entry_date=str(position.get("entry_date") or today),
        state="filled",
    )
    emergency = None
    exit_config = dict(paper)
    if reason == "invalidation":
        emergency = EmergencyExitRequest(
            ticker=state.ticker,
            reason_code="severe_invalidation_breach",
            manual_confirmation="",
        )
        same_day = dict(exit_config.get("same_day_exit") or {})
        same_day["manual_confirmation_required"] = False
        exit_config["same_day_exit"] = same_day
    return can_exit_position(state, today=today, emergency_request=emergency, config=exit_config)


def _now_iso(now: datetime | None) -> str:
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    return current.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
