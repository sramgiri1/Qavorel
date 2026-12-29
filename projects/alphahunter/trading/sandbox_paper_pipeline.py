"""One-shot Ready Now to E*TRADE sandbox paper order pipeline."""

from __future__ import annotations

import argparse
import html
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.automation.automation_config import load_config
from projects.alphahunter.trading.runtime_config import resolve_trading_automation_config_path
from projects.alphahunter.automation.emailer import Emailer
from projects.alphahunter.broker.broker_audit import write_audit_event
from projects.alphahunter.broker.broker_errors import BrokerOrderError, BrokerSafetyError
from projects.alphahunter.broker.broker_redaction import redact
from projects.alphahunter.broker.etrade.etrade_account_selection import resolve_account_id_key
from projects.alphahunter.broker.etrade.etrade_client import ETradeClient
from projects.alphahunter.broker.etrade.etrade_config import credentials_from_env, load_etrade_config
from projects.alphahunter.broker.etrade.etrade_orders import cancel_order, extract_order_id, place_order, preview_order, ticket_preview_fingerprint
from projects.alphahunter.broker.etrade.etrade_token_store import load_token
from projects.alphahunter.broker.etrade.etrade_types import ETradeOrderTicket
from projects.alphahunter.branding.brand import PRODUCT_BRAND, brand_metadata
from projects.alphahunter.nightly.news_catalysts.news_config import NewsCatalystConfig
from projects.alphahunter.nightly.news_catalysts.news_integration import run_news_catalyst_gate_for_candidates
from projects.alphahunter.nightly.setup_repair import reanchor_plan_for_quote
from projects.alphahunter.providers.etrade_market_data_provider import ETradeMarketDataProvider
from projects.alphahunter.trading.execution_fill.execution_candidate_loader import candidate_rows_from_digest_payload, order_candidates
from projects.alphahunter.trading.execution_fill.execution_fill_config import request_for_sandbox
from projects.alphahunter.trading.execution_fill.execution_fill_engine import run_execution_fill

from .sandbox_paper_email import render_sandbox_order_html, render_sandbox_order_text, sandbox_order_inline_images, sandbox_order_subject, write_sandbox_order_email_preview
from .broker_account_state import load_account_snapshot
from .order_fill_poller import poll_order_fill
from .position_reconciliation import reconcile_with_broker
from .quote_freshness import classify_quote_freshness
from .risk_halt import evaluate_risk_halt, mark_to_market_equity, runtime_kill_switch_tripped
from .sandbox_paper_ledger import append_order_rows, compute_positions, new_qavorel_order_id
from .canonical_execution_pipeline import CANONICAL_STAGES
from .sandbox_paper_ticket_builder import SandboxPaperTradeTicket, build_sandbox_paper_ticket, sandbox_ticket_blockers

OUT = Path("projects/alphahunter/output/trading/sandbox_paper")
DEFAULT_DIGEST_JSON = Path("projects/alphahunter/output/automation/digests/latest_email_digest.json")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Qavorel sandbox paper trading utilities")
    parser.add_argument("--config", default=None, help="Explicit local automation config. Defaults to automation_config.json or QAVOREL_AUTOMATION_CONFIG.")
    parser.add_argument("--sandbox-paper-list-orders", action="store_true")
    parser.add_argument("--sandbox-paper-list-positions", action="store_true")
    parser.add_argument("--sandbox-paper-portfolio-performance", action="store_true")
    parser.add_argument("--sandbox-paper-portfolio-attribution", action="store_true")
    parser.add_argument("--sandbox-paper-learning-report", action="store_true")
    parser.add_argument("--sandbox-paper-refresh-outcomes", action="store_true")
    parser.add_argument("--sandbox-paper-sell")
    parser.add_argument("--sandbox-paper-sell-all", action="store_true")
    parser.add_argument("--sandbox-paper-sell-quantity", type=int)
    parser.add_argument("--sandbox-paper-sell-percent", type=float)
    parser.add_argument("--sandbox-paper-sell-source", choices=["local-ledger", "broker-orders", "broker-portfolio", "reconciled"], default="local-ledger")
    parser.add_argument("--sandbox-paper-sell-limit-source", choices=["current-price", "bid", "last", "manual"], default="current-price")
    parser.add_argument("--sandbox-paper-sell-limit-price", type=float)
    parser.add_argument("--sandbox-paper-sell-preview-only", action="store_true")
    parser.add_argument("--confirm-sandbox-sell", action="store_true")
    parser.add_argument("--send-sandbox-sell-email", action="store_true")
    parser.add_argument("--cancel-sandbox-sell-after-place", action="store_true")
    args = parser.parse_args(argv)
    config = load_config(resolve_trading_automation_config_path(args.config))
    if args.sandbox_paper_list_orders:
        from .sandbox_paper_list import list_sandbox_orders

        result = list_sandbox_orders()
        print(f"Sandbox paper orders: {result.get('local_order_count', 0)} local row(s)")
        print("Order list: projects/alphahunter/output/trading/sandbox_paper/latest_sandbox_order_list.html")
        return 0
    if args.sandbox_paper_list_positions:
        from .sandbox_paper_list import list_sandbox_positions

        result = list_sandbox_positions()
        print(f"Sandbox paper positions: {len(result.get('positions', []))} row(s)")
        print("Positions: projects/alphahunter/output/trading/sandbox_paper/latest_sandbox_positions.html")
        return 0
    if args.sandbox_paper_portfolio_performance or args.sandbox_paper_portfolio_attribution:
        from .sandbox_portfolio_attribution import build_portfolio_attribution

        result = build_portfolio_attribution()
        portfolio = result.get("portfolio", {})
        print(f"Sandbox portfolio P/L: {portfolio.get('total_unrealized_pnl')} ({portfolio.get('total_return_pct')}%)")
        print("Attribution: projects/alphahunter/output/trading/sandbox_paper/latest_portfolio_attribution.html")
        return 0
    if args.sandbox_paper_refresh_outcomes:
        from .sandbox_outcome_tracker import refresh_sandbox_outcomes

        result = refresh_sandbox_outcomes()
        print(f"Sandbox outcomes refreshed: {len(result.get('outcomes', []))} open position(s)")
        print("Outcomes: projects/alphahunter/output/trading/sandbox_paper/latest_sandbox_outcomes.html")
        return 0
    if args.sandbox_paper_learning_report:
        from .sandbox_learning_report import build_portfolio_learning_report

        result = build_portfolio_learning_report()
        print(f"Sandbox learning report generated for {len(result.get('pl_attribution', []))} open position(s)")
        print("Learning report: projects/alphahunter/output/trading/sandbox_paper/latest_portfolio_learning_report.html")
        return 0
    if args.sandbox_paper_sell:
        from .sandbox_paper_sell import run_sandbox_paper_sell

        result = run_sandbox_paper_sell(
            config,
            tickers=args.sandbox_paper_sell,
            sell_all=bool(args.sandbox_paper_sell_all),
            sell_quantity=args.sandbox_paper_sell_quantity,
            sell_percent=args.sandbox_paper_sell_percent,
            limit_source=args.sandbox_paper_sell_limit_source,
            manual_limit_price=args.sandbox_paper_sell_limit_price,
            preview_only=bool(args.sandbox_paper_sell_preview_only),
            confirm_sell=bool(args.confirm_sandbox_sell),
            send_email=bool(args.send_sandbox_sell_email),
            cancel_after_place=bool(args.cancel_sandbox_sell_after_place),
            source=args.sandbox_paper_sell_source,
        )
        print(f"Sandbox paper sell: {result.get('placed_count', 0)} placed, {result.get('preview_succeeded_count', 0)} previewed")
        print("Sell report: projects/alphahunter/output/trading/sandbox_paper/latest_sandbox_sell_orders.html")
        return 0 if not result.get("failed_count") else 2
    print("No sandbox paper action requested.")
    return 0


def run_sandbox_paper_pipeline(
    automation_config: dict[str, Any],
    *,
    digest_json_path: str | Path | None = None,
    run_id: str | None = None,
    quantity: int | None = None,
    max_orders: int | None = None,
    preview_only: bool = False,
    confirm_place: bool = False,
    send_email: bool = False,
    cancel_after_place: bool = False,
    sections: str | list[str] = "sp500,emerging,market",
    source: str = "fresh-run-ready-now",
    dry_run: bool = False,
    client: Any | None = None,
    mode_label: str | None = None,
    exclude_existing_positions: bool = False,
    allow_partial_execution_batch: bool = True,
    require_full_execution_batch: bool = False,
    allow_unscored_fallback_pools: bool = False,
    watchlist: str | list[str] | None = None,
    watchlist_file: str | None = None,
) -> dict[str, Any]:
    run_id = run_id or _run_id()
    started_at = _now()
    selected_sections = _section_set(sections)
    write_audit_event("sandbox_paper_pipeline_started", environment="sandbox", status="started", details={"run_id": run_id, "quantity": quantity, "source": source})
    digest_payload = _load_digest_payload(digest_json_path)
    from .stale_report_gate import assert_report_actionable

    assert_report_actionable(digest_payload, path=digest_json_path or DEFAULT_DIGEST_JSON)
    selection_mode = str(automation_config.get("_selection_mode") or automation_config.get("selection_mode") or "live-first")
    from projects.alphahunter.nightly.core_watchlist.watchlist_controls import load_watchlist_controls, parse_watchlist_tickers
    from projects.alphahunter.trading.execution_fill.execution_candidate_loader import filter_candidates_for_sections
    from projects.alphahunter.trading.sandbox_batch_risk import daily_sandbox_usage, load_sandbox_risk_config

    if watchlist:
        automation_config = {**automation_config, "watchlist": watchlist}
    if watchlist_file:
        automation_config = {**automation_config, "watchlist_file": watchlist_file}
    controls = load_watchlist_controls(automation_config)
    watchlist_tickers = parse_watchlist_tickers(watchlist) or list(controls.get("watchlist") or [])
    excluded_tickers = list(controls.get("excluded_tickers") or [])
    candidates = order_candidates(candidate_rows_from_digest_payload(digest_payload, selected_sections), selection_mode=selection_mode)
    candidates = filter_candidates_for_sections(candidates, selected_sections, allow_unscored_fallback_pools=allow_unscored_fallback_pools)
    filtered_candidates = []
    for candidate in candidates:
        row = candidate.get("row") if isinstance(candidate.get("row"), dict) else {}
        ticker = str(row.get("ticker") or "").upper()
        if ticker and ticker in set(excluded_tickers):
            continue
        if watchlist_tickers and ticker not in set(watchlist_tickers):
            continue
        filtered_candidates.append(candidate)
    candidates = filtered_candidates
    if quantity is not None:
        for candidate in candidates:
            if isinstance(candidate.get("row"), dict):
                candidate["row"]["_quantity_override"] = int(quantity)
                candidate["row"]["quantity_source"] = "user_cli_flag"
    risk_config = load_sandbox_risk_config()
    usage = daily_sandbox_usage(fail_closed=bool(confirm_place and not preview_only))
    from projects.alphahunter.trading.sandbox_batch_risk import remaining_batch_slots

    batch_state = {
        "daily_notional_used": float(usage.get("daily_notional_used") or 0.0),
        "new_positions_today": int(usage.get("new_positions_today") or 0),
        "risk_config": risk_config,
        "remaining_candidates": len(candidates),
        "max_orders": int(max_orders) if max_orders is not None else None,
    }
    batch_state["remaining_slots"] = remaining_batch_slots(
        new_positions_today=batch_state["new_positions_today"],
        remaining_candidates=batch_state["remaining_candidates"] if batch_state["max_orders"] is None else min(batch_state["remaining_candidates"], max(0, batch_state["max_orders"])),
        config=risk_config,
    )
    allow_partial = bool(allow_partial_execution_batch) and not bool(require_full_execution_batch)
    automation_config = {
        **automation_config,
        "require_sandbox_quote_validation": True,
        "require_realtime_quotes": True if automation_config.get("require_realtime_quotes") is None else bool(automation_config.get("require_realtime_quotes")),
        "block_sandbox_if_delayed_quote": True if automation_config.get("block_sandbox_if_delayed_quote") is None else bool(automation_config.get("block_sandbox_if_delayed_quote")),
        "allow_yfinance_order_pricing": False,
    }
    if automation_config.get("disable_sandbox_quote_validation"):
        automation_config["require_sandbox_quote_validation"] = False
    if automation_config.get("allow_sandbox_with_news_unavailable"):
        for candidate in candidates:
            if isinstance(candidate.get("row"), dict):
                candidate["row"]["allow_sandbox_with_news_unavailable"] = True
                if str(candidate["row"].get("news_gate_status") or "").lower() in {"unavailable", "stale", ""}:
                    candidate["row"]["sandbox_news_gate_override_used"] = True
                    write_audit_event(
                        "sandbox_news_gate_override_used",
                        environment="sandbox",
                        status="warning",
                        details={"ticker": candidate["row"].get("ticker"), "reason": "allow_sandbox_with_news_unavailable"},
                    )
    if automation_config.get("allow_sandbox_with_severe_negative_news"):
        for candidate in candidates:
            if isinstance(candidate.get("row"), dict):
                candidate["row"]["allow_sandbox_with_severe_negative_news"] = True
                if int(_number(candidate["row"].get("severe_negative_count")) or 0) > 0:
                    candidate["row"]["sandbox_news_gate_override_used"] = True
                    write_audit_event(
                        "sandbox_news_gate_override_used",
                        environment="sandbox",
                        status="warning",
                        details={"ticker": candidate["row"].get("ticker"), "reason": "allow_sandbox_with_severe_negative_news"},
                    )
    account_source = _account_id_key_source()
    target_count = int(max_orders) if max_orders is not None else max(0, len(candidates))
    fill_request = request_for_sandbox(
        run_id=run_id,
        profile_name=str(automation_config.get("_run_profile") or mode_label or "sandbox-paper"),
        target_ticket_count=target_count,
        quantity=quantity,
        preview_only=preview_only,
        confirm_place=confirm_place,
        selection_mode=selection_mode,
        exclude_existing_holdings=bool(exclude_existing_positions),
        allow_partial_execution_batch=bool(allow_partial),
        selected_section_groups=sorted(selected_sections),
        allow_unscored_fallback_pools=bool(allow_unscored_fallback_pools),
        excluded_tickers=excluded_tickers,
        watchlist_tickers=watchlist_tickers,
    )
    max_total_candidates = _number(automation_config.get("_fill_max_total_candidates") or automation_config.get("fill_max_total_candidates"))
    if max_total_candidates and max_total_candidates > 0:
        fill_request.max_total_candidates = int(max_total_candidates)
    account_id_key_for_fill = None
    try:
        account_id_key_for_fill = resolve_account_id_key(environment="sandbox", required=False)
    except Exception:
        account_id_key_for_fill = None
    if confirm_place and client is not None and account_id_key_for_fill:
        try:
            snapshot = load_account_snapshot(client, str(account_id_key_for_fill))
            fill_request.open_order_tickers = [
                str(item.get("ticker") or "").upper()
                for item in snapshot.get("open_orders") or []
                if str(item.get("ticker") or "").strip()
            ]
            fill_request.open_orders_loaded = True
        except Exception:
            fill_request.open_orders_loaded = False
    fill_result = run_execution_fill(
        fill_request,
        candidates,
        automation_config=automation_config,
        quote_validator=_execution_quote_validator,
        news_validator=_execution_news_validator if _sandbox_news_check_enabled(automation_config) else None,
        ticket_builder=lambda row, run_id, source_section, quantity, account_id_key_source: _sandbox_execution_ticket_builder(
            row,
            run_id,
            source_section,
            quantity,
            account_id_key_source,
            batch_state=batch_state,
        ),
        account_id_key_source=account_source,
        broker_client=client if confirm_place else None,
        account_id_key=str(account_id_key_for_fill) if confirm_place and account_id_key_for_fill else None,
    )
    tickets: list[SandboxPaperTradeTicket] = list(fill_result.tickets_for_broker)
    rejected: list[dict[str, Any]] = list(fill_result.rejections)
    excluded_existing_positions: list[dict[str, Any]] = [
        {"ticker": item.get("ticker"), "source_section": item.get("source_section"), "source_pool": item.get("source_pool"), "reason": "existing_sandbox_position", "existing_quantity": item.get("existing_quantity")}
        for item in fill_result.skipped_existing_holdings
    ]
    preflight_errors: list[str] = []
    active_client = client
    account_id_key: str | None = None
    etrade_config = _sandbox_etrade_config(confirm_place=confirm_place, preview_only=preview_only)
    if tickets:
        preflight_errors = _preflight_errors(etrade_config, confirm_place=confirm_place, preview_only=preview_only)
        if not preflight_errors:
            try:
                account_id_key = resolve_account_id_key(environment="sandbox", required=True)
            except Exception as exc:
                preflight_errors.append(f"{type(exc).__name__}: {exc}")
        if not preflight_errors:
            active_client = active_client or ETradeClient(etrade_config)
        if not preflight_errors and confirm_place and not preview_only and active_client is not None and account_id_key:
            recon = reconcile_with_broker(active_client, str(account_id_key))
            if not recon.get("matched"):
                preflight_errors.append("Sandbox ledger and broker positions do not reconcile.")
            snapshot = recon.get("account_snapshot") or load_account_snapshot(active_client, str(account_id_key))
            equity = mark_to_market_equity(snapshot.get("positions") or [], cash=float(snapshot.get("buying_power") or 0))
            halt = evaluate_risk_halt(equity=equity, config=etrade_config)
            if halt.get("halted") or runtime_kill_switch_tripped():
                preflight_errors.append("Risk halt kill switch is tripped.")
    orders: list[dict[str, Any]] = []
    if preflight_errors:
        for ticket in tickets:
            orders.append({"ticket": ticket.to_dict(), "preview_status": "not_requested", "place_status": "blocked", "error": "; ".join(preflight_errors)})
    else:
        for index, ticket in enumerate(tickets, start=1):
            orders.append(
                _preview_and_maybe_place(
                    active_client,
                    etrade_config,
                    ticket,
                    account_id_key=account_id_key,
                    preview_only=preview_only,
                    confirm_place=confirm_place,
                    cancel_after_place=cancel_after_place,
                    client_order_id=_client_order_id(run_id, index),
                )
            )
    append_order_rows(orders)
    payload = _summary_payload(
        run_id=run_id,
        started_at=started_at,
        quantity=quantity,
        preview_only=preview_only,
        confirm_place=confirm_place,
        cancel_after_place=cancel_after_place,
        tickets=tickets,
        orders=orders,
        rejected=rejected,
        excluded_existing_positions=excluded_existing_positions,
        preflight_errors=preflight_errors,
        digest_json_path=digest_json_path or DEFAULT_DIGEST_JSON,
        mode_label=mode_label,
        execution_fill=fill_result.to_dict(),
        risk_config=risk_config,
    )
    paths = write_sandbox_paper_outputs(payload)
    payload["output_paths"] = paths
    email_result = {"success": True, "sent": False, "dry_run": True, "error_message": None}
    if send_email:
        subject = sandbox_order_subject(payload)
        text = render_sandbox_order_text(payload)
        html_body = render_sandbox_order_html(payload)
        email_result = Emailer(automation_config).send_email(subject, text, dry_run=dry_run, html_body=html_body, plain_text=text, inline_images=sandbox_order_inline_images(payload))
        write_audit_event(
            "sandbox_paper_email_sent",
            environment="sandbox",
            status="succeeded" if email_result.get("success") else "failed",
            details={"subject": subject, "sent": bool(email_result.get("sent")), "dry_run": bool(email_result.get("dry_run"))},
        )
    payload["email_result"] = redact(email_result)
    write_sandbox_paper_outputs(payload)
    write_audit_event(
        "sandbox_paper_pipeline_completed",
        environment="sandbox",
        status=payload["status"],
        details={"run_id": run_id, "placed_count": payload["placed_count"], "preview_succeeded_count": payload["preview_succeeded_count"]},
    )
    return payload


def write_sandbox_paper_outputs(payload: dict[str, Any]) -> dict[str, str]:
    OUT.mkdir(parents=True, exist_ok=True)
    safe = redact(payload)
    orders_json = OUT / "latest_sandbox_paper_orders.json"
    summary_json = OUT / "latest_sandbox_paper_summary.json"
    diagnostics_json = OUT / "latest_sandbox_paper_diagnostics.json"
    orders_html = OUT / "latest_sandbox_paper_orders.html"
    diagnostics_html = OUT / "latest_sandbox_paper_diagnostics.html"
    orders_json.write_text(json.dumps(safe, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    summary = {
        **brand_metadata(),
        "generated_at": payload.get("generated_at"),
        "status": payload.get("status"),
        "environment": payload.get("environment"),
        "quantity": payload.get("quantity"),
        "ticket_count": payload.get("ticket_count"),
        "preview_succeeded_count": payload.get("preview_succeeded_count"),
        "placed_count": payload.get("placed_count"),
        "failed_count": payload.get("failed_count"),
        "excluded_existing_positions_count": payload.get("excluded_existing_positions_count", 0),
        "execution_fill_status": payload.get("execution_fill_status"),
        "search_terminal_status": payload.get("search_terminal_status"),
        "placement_release_status": payload.get("placement_release_status"),
        "execution_requested_count": payload.get("execution_requested_count"),
        "execution_built_count": payload.get("execution_built_count"),
        "execution_ticket_count": payload.get("execution_ticket_count"),
        "production_endpoint_used": False,
        "live_orders_placed": 0,
    }
    summary_json.write_text(json.dumps(redact(summary), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    diagnostics = {
        **brand_metadata(),
        "generated_at": payload.get("generated_at"),
        "preflight_errors": payload.get("preflight_errors", []),
        "rejected_count": len(payload.get("rejected_candidates", [])),
        "rejected_candidates": payload.get("rejected_candidates", []),
        "excluded_existing_positions_count": payload.get("excluded_existing_positions_count", 0),
        "excluded_existing_positions": payload.get("excluded_existing_positions", []),
        "execution_fill_status": payload.get("execution_fill_status"),
        "search_terminal_status": payload.get("search_terminal_status"),
        "placement_release_status": payload.get("placement_release_status"),
        "execution_fill": payload.get("execution_fill", {}),
    }
    diagnostics_json.write_text(json.dumps(redact(diagnostics), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    orders_html.write_text(render_sandbox_order_html(safe), encoding="utf-8")
    diagnostics_html.write_text(_diagnostics_html(redact(diagnostics)), encoding="utf-8")
    email_paths = write_sandbox_order_email_preview(safe)
    return {
        "orders_json": str(orders_json),
        "orders_html": str(orders_html),
        "summary_json": str(summary_json),
        "email_html": email_paths["html"],
        "diagnostics_json": str(diagnostics_json),
        "diagnostics_html": str(diagnostics_html),
    }


def _preview_and_maybe_place(
    client: Any,
    config: dict[str, Any],
    ticket: SandboxPaperTradeTicket,
    *,
    account_id_key: str | None,
    preview_only: bool,
    confirm_place: bool,
    cancel_after_place: bool,
    client_order_id: str,
) -> dict[str, Any]:
    qavorel_order_id = new_qavorel_order_id()
    order_ticket = ETradeOrderTicket(
        symbol=ticket.ticker,
        quantity=ticket.quantity,
        limit_price=ticket.limit_price,
        order_action="BUY",
        price_type="LIMIT",
        security_type="EQ",
        market_session="REGULAR",
        order_term="GOOD_FOR_DAY",
        client_order_id=client_order_id,
    )
    row: dict[str, Any] = {
        "qavorel_order_id": qavorel_order_id,
        "client_order_id": client_order_id,
        "ticket": ticket.to_dict(),
        "preview_status": "not_requested",
        "place_status": "not_requested",
        "cancel_status": "not_requested",
        "preview_request": _safe_order_request("POST", "/v1/accounts/{accountIdKey}/orders/preview.json", ticket, client_order_id=client_order_id),
    }
    try:
        write_audit_event("sandbox_order_preview_requested", environment="sandbox", status="requested", details={"ticker": ticket.ticker, "quantity": ticket.quantity, "limit_price": ticket.limit_price, "qavorel_order_id": qavorel_order_id})
        preview = preview_order(client, str(account_id_key or ""), order_ticket, config)
        row["preview_status"] = "succeeded" if preview.preview_id else "failed"
        row["preview_id"] = preview.preview_id
        row["preview_response"] = redact(preview.raw)
        if not preview.preview_id:
            raise BrokerSafetyError("Preview did not return previewId.")
        write_audit_event("sandbox_order_preview_succeeded", environment="sandbox", status="succeeded", details={"ticker": ticket.ticker, "quantity": ticket.quantity, "limit_price": ticket.limit_price, "qavorel_order_id": qavorel_order_id})
    except Exception as exc:
        row["preview_status"] = "failed"
        row["place_status"] = "not_requested"
        row["error"] = f"{type(exc).__name__}: {exc}"
        write_audit_event("sandbox_order_preview_failed", environment="sandbox", status="failed", details={"ticker": ticket.ticker, "error": row["error"], "qavorel_order_id": qavorel_order_id})
        return redact(row)
    if preview_only:
        row["place_status"] = "skipped_preview_only"
        return redact(row)
    if not confirm_place:
        row["place_status"] = "blocked_missing_confirmation"
        return redact(row)
    try:
        place_config = {**config, "allow_sandbox_place": True, "allow_live_place": False, "kill_switch_enabled": False}
        row["place_request"] = _safe_order_request("POST", "/v1/accounts/{accountIdKey}/orders/place.json", ticket, client_order_id=client_order_id, preview_id=str(row["preview_id"]))
        write_audit_event("sandbox_order_place_requested", environment="sandbox", status="requested", details={"ticker": ticket.ticker, "quantity": ticket.quantity, "limit_price": ticket.limit_price, "qavorel_order_id": qavorel_order_id})
        placed = place_order(client, str(account_id_key or ""), order_ticket, preview_id=str(row["preview_id"]), preview_fingerprint=ticket_preview_fingerprint(order_ticket), config=place_config)
        row["place_status"] = "succeeded"
        row["place_response"] = redact(placed)
        row["order_id"] = extract_order_id(placed)
        fill = poll_order_fill(
            client,
            str(account_id_key or ""),
            str(row.get("order_id") or ""),
            requested_quantity=ticket.quantity,
            sleep_seconds=float(config.get("fill_poll_sleep_seconds") or 0),
        )
        row["fill_status"] = fill.get("fill_status")
        row["filled_quantity"] = fill.get("filled_quantity")
        row["average_fill_price"] = fill.get("average_fill_price")
        row["broker_status"] = fill.get("broker_status")
        row["fill_poll"] = fill
        write_audit_event("sandbox_order_place_succeeded", environment="sandbox", status="succeeded", details={"ticker": ticket.ticker, "quantity": ticket.quantity, "limit_price": ticket.limit_price, "order_id": row.get("order_id"), "qavorel_order_id": qavorel_order_id})
        if cancel_after_place:
            cancelled = cancel_order(client, str(account_id_key or ""), str(row.get("order_id") or ""), config=config)
            row["cancel_status"] = "succeeded"
            row["cancel_response"] = redact(cancelled)
    except Exception as exc:
        row["place_status"] = "failed"
        row["error"] = f"{type(exc).__name__}: {exc}"
        write_audit_event("sandbox_order_place_failed", environment="sandbox", status="failed", details={"ticker": ticket.ticker, "error": row["error"], "qavorel_order_id": qavorel_order_id})
    return redact(row)


def _safe_order_request(
    method: str,
    endpoint_template: str,
    ticket: SandboxPaperTradeTicket,
    *,
    client_order_id: str,
    preview_id: str | None = None,
) -> dict[str, Any]:
    payload = {
        "method": method,
        "endpoint_template": endpoint_template,
        "environment": "sandbox",
        "ticker": ticket.ticker,
        "quantity": ticket.quantity,
        "order_action": "BUY",
        "order_type": "LIMIT",
        "limit_price": ticket.limit_price,
        "market_session": "REGULAR",
        "order_term": "GOOD_FOR_DAY",
        "client_order_id": client_order_id,
    }
    if preview_id:
        payload["preview_id_present"] = True
    return payload


def _summary_payload(
    *,
    run_id: str,
    started_at: str,
    quantity: int | None,
    preview_only: bool,
    confirm_place: bool,
    cancel_after_place: bool,
    tickets: list[SandboxPaperTradeTicket],
    orders: list[dict[str, Any]],
    rejected: list[dict[str, Any]],
    excluded_existing_positions: list[dict[str, Any]],
    preflight_errors: list[str],
    digest_json_path: str | Path,
    mode_label: str | None = None,
    execution_fill: dict[str, Any] | None = None,
    risk_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    preview_succeeded = sum(1 for item in orders if item.get("preview_status") == "succeeded")
    placed = sum(1 for item in orders if item.get("place_status") == "succeeded")
    failed = sum(1 for item in orders if item.get("preview_status") == "failed" or item.get("place_status") == "failed")
    status = "preflight_failed" if preflight_errors else "completed"
    limits = (risk_config or {}).get("limits", risk_config or {})
    daily_cap = _number_or_none(limits.get("max_daily_order_notional"))
    single_cap = _number_or_none(limits.get("max_single_order_notional"))
    effective_orders = None
    max_new = limits.get("sandbox_max_new_positions_per_day")
    if max_new in {None, ""}:
        max_new = 5
    if daily_cap and single_cap and single_cap > 0:
        spread_cap = min(float(single_cap), float(daily_cap) / max(1, int(max_new)))
        effective_orders = int(max_new) if spread_cap > 0 else int(daily_cap // single_cap)
    return {
        **brand_metadata(),
        "run_id": run_id,
        "generated_at": _now(),
        "started_at": started_at,
        "environment": "sandbox",
        "broker": "etrade",
        "status": status,
        "preview_only": bool(preview_only),
        "sandbox_batch_place_confirmed": bool(confirm_place),
        "cancel_after_place": bool(cancel_after_place),
        "production_endpoint_used": False,
        "live_orders_placed": 0,
        "order_type": "LIMIT",
        "order_action": "BUY",
        "quantity": int(quantity) if quantity is not None else None,
        "quantity_mode": "fixed_override" if quantity is not None else "risk_per_trade",
        "canonical_stages": list(CANONICAL_STAGES),
        "ticket_count": len(tickets),
        "preview_succeeded_count": preview_succeeded,
        "placed_count": placed,
        "failed_count": failed,
        "digest_json_path": str(digest_json_path),
        "mode_label": mode_label,
        "preflight_errors": preflight_errors,
        "orders": orders,
        "rejected_candidates": rejected,
        "excluded_existing_positions": excluded_existing_positions,
        "excluded_existing_positions_count": len(excluded_existing_positions),
        "execution_fill": execution_fill or {},
        "execution_fill_status": (execution_fill or {}).get("terminal_status"),
        "search_terminal_status": (execution_fill or {}).get("search_terminal_status"),
        "placement_release_status": (execution_fill or {}).get("placement_release_status"),
        "execution_requested_count": (execution_fill or {}).get("execution_requested_count"),
        "execution_built_count": (execution_fill or {}).get("execution_built_count"),
        "execution_ticket_count": (execution_fill or {}).get("execution_ticket_count"),
        "execution_candidate_attempt_limit": (execution_fill or {}).get("execution_candidate_attempt_limit"),
        "candidate_producers": (execution_fill or {}).get("candidate_producers", []),
        "daily_notional_cap": daily_cap,
        "max_single_order_notional": single_cap,
        "effective_max_orders_from_daily_notional": effective_orders,
        "daily_notional_limit_note": (
            f"max_single_order_notional is ${single_cap:g} and max_daily_order_notional is ${daily_cap:g}, "
            f"so a sandbox batch spreads the remaining daily budget across up to {effective_orders} new positions without raising those caps."
            if daily_cap is not None and single_cap is not None and effective_orders is not None
            else "Daily and single-order notional caps are taken from the loaded sandbox risk config."
        ),
    }


def _number_or_none(value: Any) -> float | None:
    try:
        if value in {None, ""}:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _sandbox_etrade_config(*, confirm_place: bool, preview_only: bool) -> dict[str, Any]:
    config = load_etrade_config()
    config.update(
        {
            "enabled": True,
            "environment": "sandbox",
            "mode": "sandbox",
            "allow_read_only": True,
            "allow_sandbox_preview": True,
            "allow_sandbox_place": bool(confirm_place and not preview_only),
            "allow_production_preview": False,
            "allow_live_place": False,
            "allow_market_orders": False,
            "allow_options": False,
            "allow_short_selling": False,
        }
    )
    return config


def _preflight_errors(config: dict[str, Any], *, confirm_place: bool, preview_only: bool) -> list[str]:
    errors: list[str] = []
    if str(config.get("environment")) != "sandbox":
        errors.append("E*TRADE environment must be sandbox.")
    if config.get("allow_live_place"):
        errors.append("Live placement must be disabled.")
    if config.get("allow_production_preview"):
        errors.append("Production preview must be disabled for sandbox paper orders.")
    if config.get("allow_market_orders"):
        errors.append("Market orders must be disabled.")
    if config.get("allow_options"):
        errors.append("Options must be disabled.")
    if config.get("allow_short_selling"):
        errors.append("Short selling must be disabled.")
    if not config.get("allow_sandbox_preview"):
        errors.append("Sandbox preview is disabled.")
    if not preview_only and not confirm_place:
        errors.append("Sandbox place requires --confirm-sandbox-batch-place.")
    if not preview_only and confirm_place and not config.get("allow_sandbox_place"):
        errors.append("Sandbox place is disabled.")
    creds = credentials_from_env()
    if not creds.get("consumer_key") or not creds.get("consumer_secret"):
        errors.append("E*TRADE sandbox API key/secret are missing.")
    token = load_token()
    if not token:
        errors.append("Sandbox OAuth access token is missing.")
    elif token.environment != "sandbox":
        errors.append("Loaded E*TRADE token is not a sandbox token.")
    return errors


def _candidate_rows_from_digest(payload: dict[str, Any], selected_sections: set[str]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    section_map = {
        "sp500_top5": ("sp500", "S&P 500 Ready Setup"),
        "emerging_leaders": ("emerging", "Emerging Ready Entry"),
        "research_plans": ("market", "Market Ready Setup"),
        "earnings_candidates": ("market", "Earnings Calendar Candidate"),
    }
    for section in payload.get("sections", []):
        if not isinstance(section, dict):
            continue
        section_id = str(section.get("section_id") or "")
        mapped = section_map.get(section_id)
        if not mapped or mapped[0] not in selected_sections:
            continue
        for item in section.get("items", []):
            if isinstance(item, dict):
                rows.append({"source_section": mapped[1], "row": item})
                write_audit_event("ready_now_candidate_loaded", environment="sandbox", status="loaded", details={"ticker": item.get("ticker"), "source_section": mapped[1]})
    return _dedupe_candidates(rows)


def _execution_quote_validator(candidates: list[dict[str, Any]], config: dict[str, Any]) -> None:
    _apply_quote_validation(candidates, config)


def _execution_news_validator(candidates: list[dict[str, Any]], config: dict[str, Any]) -> None:
    rows = [item.get("row") for item in candidates if isinstance(item.get("row"), dict)]
    missing = [
        row
        for row in rows
        if str(row.get("news_gate_status") or "").lower() in {"", "stale", "unavailable"}
    ]
    if not missing:
        return
    for row in missing:
        row["news_refresh_attempted"] = True
        row["catalyst_action_before_refresh"] = row.get("catalyst_action")
    news_config = NewsCatalystConfig(
        enabled=True,
        provider=str(config.get("_news_provider") or "auto"),
        provider_mode=str(config.get("_provider_mode") or "live"),
        max_news_calls=int(config.get("_max_news_calls") or config.get("max_news_calls") or 25),
        require_news_for_sandbox=True,
    )
    run_news_catalyst_gate_for_candidates(missing, config=news_config, provider_config=config)
    for row in missing:
        status = str(row.get("news_gate_status") or "").lower()
        row["news_refresh_succeeded"] = status not in {"", "stale", "unavailable"}
        row["catalyst_action_after_refresh"] = row.get("catalyst_action")
        if not row["news_refresh_succeeded"]:
            row["news_refresh_failure_reason"] = row.get("news_gate_reason") or row.get("news_provider_status") or "news_refresh_unavailable"


def _sandbox_news_check_enabled(config: dict[str, Any]) -> bool:
    return bool(config.get("_news_catalyst_check_enabled", True) and (config.get("_require_news_for_sandbox") or config.get("require_news_for_sandbox") or config.get("_news_provider")))


def _sandbox_execution_ticket_builder(
    row: dict[str, Any],
    run_id: str,
    source_section: str,
    quantity: int,
    account_id_key_source: str,
    batch_state: dict[str, Any] | None = None,
) -> SandboxPaperTradeTicket:
    override = row.get("_quantity_override")
    state = batch_state or {}
    ticket = build_sandbox_paper_ticket(
        row,
        run_id=run_id,
        source_section=source_section,
        quantity=int(override) if override not in {None, ""} else None,
        account_id_key_source=account_id_key_source,
        account_equity=row.get("account_equity"),
        config=state.get("risk_config"),
        daily_notional_used=float(state.get("daily_notional_used") or 0.0),
        new_positions_today=int(state.get("new_positions_today") or 0),
        remaining_batch_slots=int(state.get("remaining_slots") or 0) or None,
    )
    if batch_state is not None:
        batch_state["daily_notional_used"] = float(batch_state.get("daily_notional_used") or 0.0) + float(ticket.position_notional or 0.0)
        batch_state["new_positions_today"] = int(batch_state.get("new_positions_today") or 0) + 1
        remaining_candidates = max(0, int(batch_state.get("remaining_candidates") or 1) - 1)
        batch_state["remaining_candidates"] = remaining_candidates
        max_orders = batch_state.get("max_orders")
        remaining_order_budget = remaining_candidates if max_orders is None else max(0, int(max_orders) - int(batch_state["new_positions_today"]))
        from projects.alphahunter.trading.sandbox_batch_risk import remaining_batch_slots

        batch_state["remaining_slots"] = remaining_batch_slots(
            new_positions_today=int(batch_state["new_positions_today"]),
            remaining_candidates=remaining_order_budget if max_orders is not None else remaining_candidates,
            config=batch_state.get("risk_config"),
        )
    return ticket


def _exclude_existing_position_candidates(candidates: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    open_tickers = {
        str(position.get("ticker") or "").upper()
        for position in compute_positions()
        if int(_number(position.get("net_quantity")) or 0) > 0
    }
    if not open_tickers:
        return candidates, []
    filtered: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    for candidate in candidates:
        row = candidate.get("row") if isinstance(candidate.get("row"), dict) else {}
        ticker = str(row.get("ticker") or "").upper()
        if ticker and ticker in open_tickers:
            item = {
                "ticker": ticker,
                "source_section": candidate.get("source_section"),
                "reason": "existing_sandbox_position",
            }
            excluded.append(item)
            write_audit_event(
                "sandbox_candidate_excluded_existing_position",
                environment="sandbox",
                status="blocked",
                details=item,
            )
            continue
        filtered.append(candidate)
    return filtered, excluded


def _apply_quote_validation(candidates: list[dict[str, Any]], config: dict[str, Any]) -> None:
    market_cfg = config.get("etrade_market_data") if isinstance(config.get("etrade_market_data"), dict) else {}
    force_validation = bool(config.get("require_sandbox_quote_validation"))
    enabled = bool(force_validation or market_cfg.get("enabled", config.get("market_data_primary") in {"etrade", "auto"}))
    require_realtime = bool(config.get("require_realtime_quotes", True) or market_cfg.get("require_realtime_for_sandbox_eligibility", True))
    block_delayed = bool(config.get("block_sandbox_if_delayed_quote", True))
    max_age = float(config.get("max_quote_age_seconds") or market_cfg.get("max_quote_age_seconds") or 30)
    if not enabled and not require_realtime:
        return
    rows = [item.get("row") for item in candidates if isinstance(item.get("row"), dict)]
    symbols = [str(row.get("ticker") or "").upper() for row in rows if row.get("ticker")]
    for row in rows:
        row["quote_validation_required"] = True
        row["require_realtime_quotes"] = require_realtime
        row["readiness_before_refresh"] = _readiness(row)
        row.setdefault("plan_source", row.get("plan_source") or "saved")
    snapshots: dict[str, dict[str, Any]] = {}
    use_etrade = bool(force_validation or market_cfg.get("enabled") or config.get("market_data_primary") in {"etrade", "auto"})
    if use_etrade:
        try:
            provider = ETradeMarketDataProvider({**config, "etrade_market_data": {**market_cfg, "environment": "production"}})
            payload = provider.fetch_quotes(symbols, provider_mode=str(config.get("_provider_mode") or "live"), max_calls=int(market_cfg.get("max_quote_calls_per_run") or config.get("max_etrade_quote_calls") or 40))
            snapshots.update({str(item.get("ticker") or "").upper(): item for item in payload.get("snapshots", []) if isinstance(item, dict)})
        except Exception as exc:
            for row in rows:
                row["quote_validation_warning"] = f"etrade_quote_failed:{type(exc).__name__}"
    missing = [symbol for symbol in symbols if symbol not in snapshots]
    if missing and bool(config.get("allow_yfinance_order_pricing")):
        snapshots.update(_fetch_yfinance_quote_snapshots(missing))
    for row in rows:
        ticker = str(row.get("ticker") or "").upper()
        quote = snapshots.get(ticker)
        if not quote:
            row["quote_validation_status"] = "unavailable"
            row["quote_provider"] = "unavailable"
            row["quote_freshness_status"] = "unknown"
            row["quote_age_seconds"] = None
            continue
        realtime_status = str(quote.get("realtime_status") or "unknown")
        freshness = classify_quote_freshness(
            quote_timestamp=quote.get("quote_timestamp"),
            fetched_at=quote.get("fetched_at"),
            realtime_status=realtime_status,
            provider=quote.get("provider") or "etrade",
            max_age_seconds=max_age,
        )
        row.update(
            {
                "quote_validation_status": "passed",
                "quote_provider": quote.get("provider") or "etrade",
                "quote_realtime_status": realtime_status,
                "quote_freshness_status": freshness["quote_freshness_status"],
                "quote_bid": quote.get("bid"),
                "quote_ask": quote.get("ask"),
                "quote_spread_bps": quote.get("spread_bps"),
                "quote_fetched_at": quote.get("fetched_at"),
                "quote_timestamp": quote.get("quote_timestamp"),
                "final_quote_price": quote.get("last_price"),
                "final_bid": quote.get("bid"),
                "final_ask": quote.get("ask"),
                "final_spread_bps": quote.get("spread_bps"),
                "final_quote_provider": quote.get("provider") or "etrade",
                "final_quote_status": realtime_status,
                "final_quote_fetched_at": quote.get("fetched_at"),
                "final_quote_timestamp": quote.get("quote_timestamp"),
                "quote_age_seconds": freshness["quote_age_seconds"],
                "max_quote_age_seconds": max_age,
            }
        )
        if quote.get("last_price"):
            row["current_price"] = quote.get("last_price")
        _recompute_readiness_after_refresh(row)
        _repair_plan_after_quote_refresh(row, config)
        if freshness["quote_is_stale"]:
            row["quote_validation_status"] = "stale"
        if str(quote.get("provider") or "").lower() == "yfinance" or (block_delayed and realtime_status != "realtime"):
            row["quote_validation_status"] = "delayed_or_unknown"


def _fetch_yfinance_quote_snapshots(symbols: list[str]) -> dict[str, dict[str, Any]]:
    clean = [str(symbol or "").upper().strip() for symbol in symbols if str(symbol or "").strip()]
    if not clean:
        return {}
    try:
        import yfinance as yf  # type: ignore
    except Exception:
        return {}
    snapshots: dict[str, dict[str, Any]] = {}
    fetched_at = _now()
    for symbol in clean:
        try:
            info = yf.Ticker(symbol).fast_info
            last_price = _number(getattr(info, "last_price", None))
            if last_price is None:
                continue
            bid = _number(getattr(info, "bid", None))
            ask = _number(getattr(info, "ask", None))
            spread_bps = None
            if bid is not None and ask is not None and last_price > 0 and ask >= bid:
                spread_bps = round(((ask - bid) / last_price) * 10000, 2)
            snapshots[symbol] = {
                "ticker": symbol,
                "provider": "yfinance",
                "last_price": last_price,
                "bid": bid,
                "ask": ask,
                "spread_bps": spread_bps,
                "realtime_status": "delayed",
                "quote_freshness_status": "delayed",
                "fetched_at": fetched_at,
            }
        except Exception:
            continue
    return snapshots


def _recompute_readiness_after_refresh(row: dict[str, Any]) -> None:
    before = str(row.get("readiness_before_refresh") or _readiness(row))
    current = _number(row.get("current_price"))
    low, high = _entry_zone(row)
    after = before
    reason = "readiness_unchanged_after_quote_refresh"
    if current is None:
        after = "Quote Stale"
        reason = "final_quote_missing"
    elif low is None or high is None or low > high:
        after = "Plan Repair Needed"
        reason = "entry_zone_missing_or_invalid_after_refresh"
    elif "breakout" in before.lower():
        after = "Breakout Active"
        reason = "active_breakout_condition_preserved"
    elif low <= current <= high:
        after = "Entry Zone Active"
        reason = "refreshed_price_inside_entry_zone"
    elif current > high:
        after = "Wait for Pullback"
        reason = "refreshed_price_above_entry_zone"
    elif current < low:
        after = "Plan Repair Needed"
        reason = "refreshed_price_below_entry_zone"
    row["readiness_after_refresh"] = after
    row["readiness_changed"] = after != before
    row["readiness_change_reason"] = reason
    row["confidence_bucket"] = _confidence_bucket(row, after)
    if after in {"Entry Zone Active", "Breakout Active"}:
        row["readiness_badge"] = after
        row["actionability_status"] = after
        row["plan_status"] = after
    elif before in {"Ready Now", "Entry Ready", "Entry Zone Active"}:
        row["readiness_badge"] = after
        row["actionability_status"] = after
        row["plan_status"] = after
        row["ready_to_enter"] = False


def _repair_plan_after_quote_refresh(row: dict[str, Any], config: dict[str, Any]) -> None:
    repair_cfg = config.get("plan_repair") if isinstance(config.get("plan_repair"), dict) else {}
    if repair_cfg.get("enabled", True) is False:
        return
    row["repair_attempted"] = True
    row["ohlcv_refresh_attempted"] = bool(row.get("requires_setup_rebuild") or row.get("ohlcv_refresh_attempted"))
    row["technical_rebuild_attempted"] = bool(row.get("requires_setup_rebuild") or row.get("technical_rebuild_attempted"))
    result = reanchor_plan_for_quote(row, config=repair_cfg)
    row["plan_repair_status"] = result.status
    row["plan_repair_reason"] = result.reason
    row["repair_succeeded"] = bool(result.succeeded)
    if not result.succeeded:
        row["repair_failure_reason"] = result.reason
    row["price_drift_pct"] = result.price_drift_pct
    row["plan_source"] = result.plan_source
    if result.succeeded:
        _recompute_readiness_after_refresh(row)
    if result.status in {"repair_needed", "repair_failed"}:
        row["confidence_bucket"] = "repair_needed"
        if repair_cfg.get("block_if_repair_fails", True):
            row["readiness_after_refresh"] = "Plan Repair Needed"
            row["readiness_badge"] = "Plan Repair Needed"
            row["ready_to_enter"] = False


def _confidence_bucket(row: dict[str, Any], readiness: str) -> str:
    quote_status = str(row.get("quote_validation_status") or "").lower()
    gate = str(row.get("news_gate_status") or "").lower()
    if quote_status in {"unavailable", "stale", "delayed_or_unknown"}:
        return "quote_stale"
    if gate == "blocked":
        return "news_blocked"
    if gate in {"unavailable", "stale", ""} and not row.get("allow_sandbox_with_news_unavailable"):
        return "entry_ready_but_news_pending" if readiness in {"Entry Zone Active", "Breakout Active"} else "analysis_only"
    if readiness in {"Entry Zone Active", "Breakout Active", "Support Entry Active", "Retest Entry Active"}:
        return "sandbox_eligible"
    if "pullback" in readiness.lower():
        return "wait_for_pullback"
    if "trigger" in readiness.lower() or "breakout" in readiness.lower():
        return "trigger_watch"
    if "repair" in readiness.lower():
        return "repair_needed"
    return "actionable_watch"


def _readiness(row: dict[str, Any]) -> str:
    for key in ("readiness_badge", "ready_to_enter_status", "actionability_status", "plan_status"):
        value = str(row.get(key) or "").strip()
        if value:
            return value
    return "Watch-First"


def _entry_zone(row: dict[str, Any]) -> tuple[float | None, float | None]:
    low = _number(row.get("ideal_entry_low") or row.get("entry_low"))
    high = _number(row.get("ideal_entry_high") or row.get("entry_high"))
    if low is not None and high is not None:
        return low, high
    text = str(row.get("entry_zone") or row.get("ideal_entry_zone") or "")
    import re

    values = [_number(match) for match in re.findall(r"\$?\d+(?:,\d{3})*(?:\.\d+)?", text)]
    values = [value for value in values if value is not None]
    if len(values) >= 2:
        return values[0], values[1]
    if len(values) == 1:
        return values[0], values[0]
    return low, high


def _dedupe_candidates(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    output: list[dict[str, Any]] = []
    for row in rows:
        ticker = str(row.get("row", {}).get("ticker") or "").upper()
        key = f"{ticker}:{row.get('source_section')}"
        if key in seen:
            continue
        seen.add(key)
        output.append(row)
    return output


def _load_digest_payload(path: str | Path | None) -> dict[str, Any]:
    source = Path(path) if path else DEFAULT_DIGEST_JSON
    if not source.exists():
        raise BrokerSafetyError(f"Digest JSON not found for sandbox paper source: {source}")
    payload = json.loads(source.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise BrokerSafetyError("Digest JSON payload is invalid.")
    return payload


def _account_id_key_source() -> str:
    if os.environ.get("QAVOREL_ETRADE_ACCOUNT_ID_KEY"):
        return "QAVOREL_ETRADE_ACCOUNT_ID_KEY"
    if os.environ.get("ALPHAHUNTER_ETRADE_ACCOUNT_ID_KEY"):
        return "ALPHAHUNTER_ETRADE_ACCOUNT_ID_KEY"
    return "latest_account_selection.secure.json"


def _section_set(sections: str | list[str]) -> set[str]:
    if isinstance(sections, str):
        values = [item.strip().lower() for item in sections.split(",")]
    else:
        values = [str(item).strip().lower() for item in sections]
    return {item for item in values if item} or {"sp500", "emerging", "market"}


def _client_order_id(run_id: str, index: int) -> str:
    digits = "".join(ch for ch in run_id if ch.isdigit())[-10:] or str(int(datetime.now(timezone.utc).timestamp()))
    return f"QAVSB{digits}{index:02d}"[:20]


def _diagnostics_html(payload: dict[str, Any]) -> str:
    rows = ""
    for item in payload.get("rejected_candidates", []):
        rows += (
            "<tr>"
            f"<td>{html.escape(str(item.get('ticker') or ''))}</td>"
            f"<td>{html.escape(str(item.get('source_section') or ''))}</td>"
            f"<td>{html.escape(str(item.get('reason') or ''))}</td>"
            "</tr>"
        )
    rows = rows or "<tr><td colspan='3'>No rejected candidates.</td></tr>"
    preflight = "<br>".join(html.escape(str(item)) for item in payload.get("preflight_errors", [])) or "None"
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Sandbox Paper Diagnostics</title>"
        "<style>body{font-family:Arial,sans-serif;margin:28px;color:#111827}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left}</style>"
        "</head><body><h1>Qavorel Sandbox Paper Diagnostics</h1>"
        f"<p><strong>Preflight:</strong> {preflight}</p>"
        f"<table><thead><tr><th>Ticker</th><th>Source</th><th>Reason</th></tr></thead><tbody>{rows}</tbody></table>"
        "</body></html>"
    )


def _run_id() -> str:
    return _now().replace("-", "").replace(":", "").replace("Z", "Z")


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _number(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value).replace(",", "").strip())
    except ValueError:
        return None


if __name__ == "__main__":
    raise SystemExit(main())
