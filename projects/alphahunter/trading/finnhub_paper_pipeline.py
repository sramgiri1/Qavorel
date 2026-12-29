"""Local Finnhub paper-trading pipeline.

Reuses sandbox-5 candidate selection, news, sentiment, readiness, and risk
checks. Simulated fills are priced from Finnhub quotes and recorded in a
separate local ledger. This mode never calls E*TRADE.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from projects.alphahunter.broker.broker_audit import write_audit_event
from projects.alphahunter.broker.broker_errors import BrokerOrderError
from projects.alphahunter.broker.broker_redaction import redact
from projects.alphahunter.branding.brand import brand_metadata
from projects.alphahunter.nightly.core_watchlist.watchlist_controls import load_watchlist_controls, parse_watchlist_tickers
from projects.alphahunter.trading.execution_fill.execution_candidate_loader import (
    candidate_rows_from_digest_payload,
    filter_candidates_for_sections,
    order_candidates,
)
from projects.alphahunter.trading.execution_fill.execution_fill_engine import run_execution_fill
from projects.alphahunter.trading.finnhub_paper_config import apply_slippage, load_finnhub_paper_config
from projects.alphahunter.trading.finnhub_paper_eligibility import paper_order_price_blockers
from projects.alphahunter.trading.finnhub_paper_exits import refresh_and_manage_positions
from projects.alphahunter.trading.finnhub_paper_ledger import append_ledger_event, open_positions, save_meta
from projects.alphahunter.trading.finnhub_paper_quotes import apply_finnhub_quote_validation
from projects.alphahunter.trading.finnhub_paper_report import write_performance_report
from projects.alphahunter.trading.finnhub_paper_risk import daily_paper_usage, remaining_batch_slots, trading_session_date
from projects.alphahunter.trading.finnhub_quote_client import fetch_finnhub_quote
from projects.alphahunter.trading.market_calendar import is_regular_session_open
from projects.alphahunter.trading.sandbox_paper_pipeline import (
    _execution_news_validator,
    _load_digest_payload,
    _sandbox_news_check_enabled,
    _section_set,
)
from projects.alphahunter.trading.sandbox_paper_ticket_builder import build_sandbox_paper_ticket
from projects.alphahunter.trading.stale_report_gate import assert_report_actionable

OUT = Path("projects/alphahunter/output/trading/finnhub_paper")
DEFAULT_DIGEST_JSON = Path("projects/alphahunter/output/automation/digests/latest_email_digest.json")
QuoteFetcher = Callable[[list[str]], dict[str, dict[str, Any]]]


def run_finnhub_paper_pipeline(
    automation_config: dict[str, Any],
    *,
    digest_json_path: str | Path | None = None,
    run_id: str | None = None,
    quantity: int | None = None,
    max_orders: int | None = None,
    sections: str | list[str] = "sp500,emerging,market",
    watchlist: str | list[str] | None = None,
    watchlist_file: str | None = None,
    quote_fetcher: QuoteFetcher | None = None,
    now: datetime | None = None,
    manage_positions: bool = True,
    allow_unscored_fallback_pools: bool = False,
) -> dict[str, Any]:
    run_id = run_id or _run_id()
    started_at = _now()
    paper = load_finnhub_paper_config(automation_config)
    write_audit_event(
        "finnhub_paper_pipeline_started",
        environment="finnhub_paper",
        status="started",
        details={"run_id": run_id, "etrade_called": False},
    )
    session_open, session_reason = is_regular_session_open(now)
    manage_result = {"exits": [], "marked_positions": [], "closed_count": 0, "etrade_called": False}
    if manage_positions:
        manage_result = refresh_and_manage_positions(
            apply_exits=True,
            quote_fetcher=quote_fetcher,
            now=now,
            config=paper,
        )
    preflight_errors: list[str] = []
    if not session_open:
        preflight_errors.append(session_reason or "market_closed")
    try:
        usage = daily_paper_usage(fail_closed=True)
        existing = open_positions(fail_closed=True)
    except Exception as exc:
        usage = {"daily_notional_used": 0.0, "new_positions_today": 0, "tickers": []}
        existing = []
        preflight_errors.append(f"ledger_read_failed:{type(exc).__name__}")
    tickets = []
    rejected: list[dict[str, Any]] = []
    fills: list[dict[str, Any]] = []
    fill_result_dict: dict[str, Any] = {}
    if not preflight_errors:
        digest_payload = _load_digest_payload(digest_json_path)
        assert_report_actionable(digest_payload, path=digest_json_path or DEFAULT_DIGEST_JSON)
        selected_sections = _section_set(sections)
        selection_mode = str(automation_config.get("_selection_mode") or automation_config.get("selection_mode") or "live-first")
        if watchlist:
            automation_config = {**automation_config, "watchlist": watchlist}
        if watchlist_file:
            automation_config = {**automation_config, "watchlist_file": watchlist_file}
        controls = load_watchlist_controls(automation_config)
        watchlist_tickers = parse_watchlist_tickers(watchlist) or list(controls.get("watchlist") or [])
        excluded_tickers = list(controls.get("excluded_tickers") or [])
        candidates = order_candidates(candidate_rows_from_digest_payload(digest_payload, selected_sections), selection_mode=selection_mode)
        candidates = filter_candidates_for_sections(candidates, selected_sections, allow_unscored_fallback_pools=allow_unscored_fallback_pools)
        held = {str(pos.get("ticker") or "").upper() for pos in existing}
        filtered = []
        for candidate in candidates:
            row = candidate.get("row") if isinstance(candidate.get("row"), dict) else {}
            ticker = str(row.get("ticker") or "").upper()
            if ticker and ticker in set(excluded_tickers):
                continue
            if watchlist_tickers and ticker not in set(watchlist_tickers):
                continue
            if ticker in held:
                rejected.append({"ticker": ticker, "reason": "existing_finnhub_paper_position"})
                continue
            filtered.append(candidate)
        candidates = filtered
        if quantity is not None:
            for candidate in candidates:
                if isinstance(candidate.get("row"), dict):
                    candidate["row"]["_quantity_override"] = int(quantity)
                    candidate["row"]["quantity_source"] = "user_cli_flag"
        target_count = int(max_orders) if max_orders is not None else 5
        batch_state = {
            "daily_notional_used": float(usage.get("daily_notional_used") or 0.0),
            "new_positions_today": int(usage.get("new_positions_today") or 0),
            "risk_config": paper,
            "remaining_candidates": len(candidates),
            "max_orders": target_count,
            "orders_placed_this_run": 0,
        }
        batch_state["remaining_slots"] = remaining_batch_slots(
            new_positions_today=batch_state["new_positions_today"],
            remaining_candidates=batch_state["remaining_candidates"],
            config=paper,
            max_orders=batch_state["max_orders"],
            orders_placed_this_run=0,
        )
        pipeline_config = {
            **automation_config,
            "require_sandbox_quote_validation": True,
            "require_realtime_quotes": False,
            "allow_yfinance_order_pricing": False,
            "max_quote_age_seconds": paper["max_quote_age_seconds"],
            "_require_news_for_sandbox": True,
            "require_news_for_sandbox": True,
            "_news_provider": automation_config.get("_news_provider") or "finnhub",
        }

        def _quote_validator(rows: list[dict[str, Any]], config: dict[str, Any]) -> None:
            apply_finnhub_quote_validation(rows, config, quote_fetcher=quote_fetcher, now=now)

        from projects.alphahunter.trading.execution_fill.execution_fill_config import request_for_finnhub_paper

        fill_request = request_for_finnhub_paper(
            run_id=run_id,
            profile_name=str(automation_config.get("_run_profile") or "paper-5"),
            target_ticket_count=target_count,
            quantity=quantity,
            selection_mode=selection_mode,
            excluded_tickers=excluded_tickers,
            watchlist_tickers=watchlist_tickers,
            allow_unscored_fallback_pools=allow_unscored_fallback_pools,
        )
        fill_result = run_execution_fill(
            fill_request,
            candidates,
            automation_config=pipeline_config,
            quote_validator=_quote_validator,
            news_validator=_execution_news_validator if _sandbox_news_check_enabled(pipeline_config) else None,
            ticket_builder=lambda row, run_id, source_section, quantity, account_id_key_source: _paper_ticket_builder(
                row,
                run_id,
                source_section,
                quantity,
                account_id_key_source,
                batch_state=batch_state,
            ),
            account_id_key_source="not_required",
            broker_client=None,
            account_id_key=None,
        )
        tickets = list(fill_result.tickets_for_broker)
        rejected.extend(fill_result.rejections)
        fill_result_dict = fill_result.to_dict()
        for ticket in tickets:
            fills.append(_simulate_buy(ticket, paper=paper, quote_fetcher=quote_fetcher, now=now))
    _ensure_spy_baseline(quote_fetcher=quote_fetcher, now=now, paper=paper)
    report = write_performance_report(quote_fetcher=quote_fetcher, now=now, config=paper)
    payload = {
        **brand_metadata(),
        "run_id": run_id,
        "generated_at": _now(),
        "started_at": started_at,
        "environment": "finnhub_paper",
        "broker": "none",
        "etrade_called": False,
        "production_endpoint_used": False,
        "live_orders_placed": 0,
        "status": "blocked" if preflight_errors else "completed",
        "session_open": session_open,
        "session_reason": session_reason,
        "preflight_errors": preflight_errors,
        "placed_count": sum(1 for item in fills if item.get("place_status") == "succeeded"),
        "failed_count": sum(1 for item in fills if item.get("place_status") == "failed"),
        "ticket_count": len(tickets),
        "orders": fills,
        "rejected_candidates": rejected,
        "position_management": manage_result,
        "execution_fill": fill_result_dict,
        "risk_limits": paper.get("limits"),
        "max_quote_age_seconds": paper.get("max_quote_age_seconds"),
        "slippage_bps": paper.get("slippage_bps"),
        "freshness_window_note": (
            "Finnhub /quote timestamps are accepted for 60 seconds. A live AAPL quote during "
            "market hours was about 15 seconds old; 60 seconds rejects last-session prints "
            "without requiring E*TRADE realtime bid/ask."
        ),
        "performance": report,
        "email_required": False,
        "email_result": {"success": True, "sent": False, "dry_run": True, "error_message": None},
    }
    payload["output_paths"] = write_finnhub_paper_outputs(payload)
    write_audit_event(
        "finnhub_paper_pipeline_completed",
        environment="finnhub_paper",
        status=payload["status"],
        details={"run_id": run_id, "placed_count": payload["placed_count"], "etrade_called": False},
    )
    return payload


def write_finnhub_paper_outputs(payload: dict[str, Any]) -> dict[str, str]:
    OUT.mkdir(parents=True, exist_ok=True)
    safe = redact(payload)
    orders_json = OUT / "latest_finnhub_paper_orders.json"
    summary_json = OUT / "latest_finnhub_paper_summary.json"
    orders_json.write_text(json.dumps(safe, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    summary = {
        **brand_metadata(),
        "generated_at": payload.get("generated_at"),
        "status": payload.get("status"),
        "environment": "finnhub_paper",
        "placed_count": payload.get("placed_count"),
        "etrade_called": False,
        "live_orders_placed": 0,
        "production_endpoint_used": False,
    }
    summary_json.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return {
        "orders_json": str(orders_json),
        "summary_json": str(summary_json),
        "performance_json": str(OUT / "latest_finnhub_paper_performance.json"),
        "performance_html": str(OUT / "latest_finnhub_paper_performance.html"),
        "portfolio_snapshot": str(OUT / "latest_portfolio_performance_snapshot.json"),
    }


def _paper_ticket_builder(
    row: dict[str, Any],
    run_id: str,
    source_section: str,
    quantity: int,
    account_id_key_source: str,
    batch_state: dict[str, Any] | None = None,
) -> Any:
    blockers = list(row.get("quote_blockers") or [])
    if str(row.get("quote_provider") or "").lower() != "finnhub":
        blockers.append("finnhub_quote_required")
    price = row.get("current_price") if row.get("current_price") not in {None, ""} else row.get("final_quote_price")
    try:
        if price is None or float(price) <= 0:
            blockers.append("zero_or_negative_quote")
    except (TypeError, ValueError):
        blockers.append("missing_quote")
    blockers.extend(paper_order_price_blockers(str(row.get("ticker") or ""), price))
    if blockers:
        raise BrokerOrderError("; ".join(dict.fromkeys(blockers)))
    row["require_realtime_quotes"] = False
    override = row.get("_quantity_override")
    state = batch_state or {}
    ticket = build_sandbox_paper_ticket(
        row,
        run_id=run_id,
        source_section=source_section,
        quantity=int(override) if override not in {None, ""} else None,
        account_id_key_source="not_required",
        config=state.get("risk_config"),
        daily_notional_used=float(state.get("daily_notional_used") or 0.0),
        new_positions_today=int(state.get("new_positions_today") or 0),
        remaining_batch_slots=int(state.get("remaining_slots") or 0) or None,
    )
    if batch_state is not None:
        batch_state["daily_notional_used"] = float(batch_state.get("daily_notional_used") or 0.0) + float(ticket.position_notional or 0.0)
        batch_state["new_positions_today"] = int(batch_state.get("new_positions_today") or 0) + 1
        batch_state["orders_placed_this_run"] = int(batch_state.get("orders_placed_this_run") or 0) + 1
        remaining_candidates = max(0, int(batch_state.get("remaining_candidates") or 1) - 1)
        batch_state["remaining_candidates"] = remaining_candidates
        batch_state["remaining_slots"] = remaining_batch_slots(
            new_positions_today=int(batch_state["new_positions_today"]),
            remaining_candidates=remaining_candidates,
            config=batch_state.get("risk_config"),
            max_orders=batch_state.get("max_orders"),
            orders_placed_this_run=int(batch_state.get("orders_placed_this_run") or 0),
        )
    return ticket


def _simulate_buy(
    ticket: Any,
    *,
    paper: dict[str, Any],
    quote_fetcher: QuoteFetcher | None,
    now: datetime | None,
) -> dict[str, Any]:
    ticker = str(getattr(ticket, "ticker", "") or "").upper()
    row = {"ticket": ticket.to_dict() if hasattr(ticket, "to_dict") else dict(ticket), "place_status": "failed", "etrade_called": False}
    session_open, session_reason = is_regular_session_open(now)
    if not session_open:
        row["error"] = session_reason or "market_closed"
        return row
    if quote_fetcher:
        quote = (quote_fetcher([ticker]) or {}).get(ticker) or {}
    else:
        quote = fetch_finnhub_quote(ticker, now=now, max_age_seconds=float(paper["max_quote_age_seconds"]))
    if not quote.get("ok"):
        row["error"] = ",".join(quote.get("blockers") or ["quote_unavailable"])
        row["quote"] = {k: quote.get(k) for k in ("ticker", "last_price", "quote_timestamp", "blockers", "fetched_at")}
        return row
    last = float(quote["last_price"])
    price_blockers = paper_order_price_blockers(ticker, last)
    if price_blockers:
        row["error"] = ",".join(price_blockers)
        row["quote"] = {k: quote.get(k) for k in ("ticker", "last_price", "quote_timestamp", "blockers", "fetched_at")}
        return row
    fill_price = apply_slippage(last, side="BUY", slippage_bps=float(paper.get("slippage_bps") or 0))
    quantity = int(getattr(ticket, "quantity", 0) or 0)
    max_single = float((paper.get("limits") or {}).get("max_single_order_notional") or 500)
    max_daily = float((paper.get("limits") or {}).get("max_daily_order_notional") or 1000)
    try:
        usage = daily_paper_usage(fail_closed=True)
    except Exception as exc:
        row["error"] = f"ledger_read_failed:{type(exc).__name__}"
        return row
    remaining_daily = max(0.0, max_daily - float(usage.get("daily_notional_used") or 0.0))
    while quantity > 0 and (quantity * fill_price > max_single + 0.001 or quantity * fill_price > remaining_daily + 0.001):
        quantity -= 1
    if quantity <= 0:
        row["error"] = "max_single_order_notional"
        return row
    notional = round(quantity * fill_price, 4)
    event = append_ledger_event(
        {
            "action": "BUY",
            "ticker": ticker,
            "quantity": quantity,
            "filled_quantity": quantity,
            "fill_price": fill_price,
            "average_fill_price": fill_price,
            "quoted_price": last,
            "limit_price": getattr(ticket, "limit_price", last),
            "position_notional": notional,
            "slippage_bps": paper.get("slippage_bps"),
            "place_status": "succeeded",
            "fill_status": "filled",
            "quote_provider": "finnhub",
            "quote_timestamp": quote.get("quote_timestamp"),
            "quote_fetched_at": quote.get("fetched_at"),
            "placed_at": _now() if now is None else now.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
            "session_date": trading_session_date(),
            "target_1": getattr(ticket, "target_1", None),
            "target_2": getattr(ticket, "target_2", None),
            "invalidation": getattr(ticket, "invalidation", None),
            "source_section": getattr(ticket, "source_section", None),
            "ticket_snapshot": ticket.to_dict() if hasattr(ticket, "to_dict") else {},
        }
    )
    row.update(
        {
            "place_status": "succeeded",
            "fill_status": "filled",
            "filled_quantity": quantity,
            "average_fill_price": fill_price,
            "quoted_price": last,
            "qavorel_order_id": event.get("qavorel_order_id"),
        }
    )
    return row


def _ensure_spy_baseline(*, quote_fetcher: QuoteFetcher | None, now: datetime | None, paper: dict[str, Any]) -> None:
    from projects.alphahunter.trading.finnhub_paper_ledger import load_meta

    meta = load_meta()
    if meta.get("spy_start_price"):
        return
    if quote_fetcher:
        quote = (quote_fetcher(["SPY"]) or {}).get("SPY") or {}
    else:
        quote = fetch_finnhub_quote("SPY", now=now, max_age_seconds=float(paper["max_quote_age_seconds"]))
    if quote.get("ok") and quote.get("last_price"):
        save_meta(
            {
                "started_at": meta.get("started_at") or _now(),
                "spy_start_price": quote.get("last_price"),
                "spy_start_timestamp": quote.get("quote_timestamp"),
                "spy_start_fetched_at": quote.get("fetched_at"),
            }
        )


def _run_id() -> str:
    return _now().replace("-", "").replace(":", "").replace("Z", "Z")


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


# Imported by the runner for utility commands.
def run_finnhub_paper_refresh(**kwargs: Any) -> dict[str, Any]:
    result = refresh_and_manage_positions(**kwargs)
    report = write_performance_report(quote_fetcher=kwargs.get("quote_fetcher"), now=kwargs.get("now"), config=kwargs.get("config"))
    result["performance"] = report
    result["output_paths"] = {
        "performance_json": "projects/alphahunter/output/trading/finnhub_paper/latest_finnhub_paper_performance.json",
        "performance_html": "projects/alphahunter/output/trading/finnhub_paper/latest_finnhub_paper_performance.html",
        "portfolio_snapshot": "projects/alphahunter/output/trading/finnhub_paper/latest_portfolio_performance_snapshot.json",
    }
    return result
