"""User-requested E*TRADE sandbox paper sell-to-close workflow."""

from __future__ import annotations

import html
import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.automation.automation_config import load_config
from projects.alphahunter.trading.runtime_config import resolve_trading_automation_config_path
from projects.alphahunter.automation.email_system.email_cards import order_card
from projects.alphahunter.automation.email_system.email_contract import build_contract
from projects.alphahunter.automation.email_system.email_context import report_status_from_payload, safety_from_payload, source_confidence_from_payload
from projects.alphahunter.automation.email_system.email_types import EmailSection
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

from .order_fill_poller import poll_order_fill
from .position_reconciliation import positions_for_sell_source, reconcile_with_broker
from .sandbox_paper_ledger import append_order_rows, compute_positions, new_qavorel_order_id, write_positions_outputs

OUT = Path("projects/alphahunter/output/trading/sandbox_paper")
SELL_JSON = OUT / "latest_sandbox_sell_orders.json"
SELL_HTML = OUT / "latest_sandbox_sell_orders.html"
SELL_EMAIL_HTML = OUT / "latest_sandbox_sell_email.html"


def run_sandbox_paper_sell(
    automation_config: dict[str, Any] | None = None,
    *,
    tickers: str | list[str],
    sell_all: bool = False,
    sell_quantity: int | None = None,
    sell_percent: float | None = None,
    limit_source: str = "current-price",
    manual_limit_price: float | None = None,
    preview_only: bool = False,
    confirm_sell: bool = False,
    send_email: bool = False,
    cancel_after_place: bool = False,
    source: str = "local-ledger",
    dry_run: bool = False,
    client: Any | None = None,
) -> dict[str, Any]:
    cfg = automation_config or load_config(resolve_trading_automation_config_path())
    requested = _tickers(tickers)
    write_audit_event("sandbox_sell_requested", environment="sandbox", status="requested", details={"tickers": requested, "source": source})
    account_id_key = None
    try:
        account_id_key = resolve_account_id_key(environment="sandbox", required=False)
    except Exception:
        account_id_key = None
    if client is not None and not account_id_key:
        account_id_key = "unresolved"
    try:
        resolved, source_meta = positions_for_sell_source(source, client=client, account_id_key=account_id_key)
    except Exception as exc:
        return {
            "status": "blocked",
            "errors": [str(exc)],
            "placed_count": 0,
            "preview_succeeded_count": 0,
            "failed_count": 0,
            "orders": [],
            "rejected": [{"ticker": ticker, "reason": str(exc)} for ticker in requested],
            "sell_source": source,
        }
    if client is not None and account_id_key:
        recon = reconcile_with_broker(client, str(account_id_key))
        if not recon.get("matched") and str(source) == "reconciled":
            return {
                "status": "blocked",
                "errors": ["Ledger and broker positions do not reconcile."],
                "placed_count": 0,
                "preview_succeeded_count": 0,
                "failed_count": 0,
                "orders": [],
                "rejected": [{"ticker": ticker, "reason": "reconciliation_mismatch"} for ticker in requested],
                "reconciliation": recon,
                "sell_source": source,
            }
        if not recon.get("matched") and str(source) in {"local-ledger", "local_ledger"}:
            # Local ledger remains selectable, but a live mismatch still blocks additional sells.
            if recon.get("status") == "mismatch":
                return {
                    "status": "blocked",
                    "errors": ["Sandbox ledger and broker positions do not reconcile."],
                    "placed_count": 0,
                    "preview_succeeded_count": 0,
                    "failed_count": 0,
                    "orders": [],
                    "rejected": [{"ticker": ticker, "reason": "reconciliation_mismatch"} for ticker in requested],
                    "reconciliation": recon,
                    "sell_source": source,
                }
    positions = {item["ticker"]: item for item in resolved}
    orders: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    for ticker in requested:
        pos = positions.get(ticker)
        if not pos or int(pos.get("net_quantity") or 0) <= 0:
            rejected.append({"ticker": ticker, "reason": "No local sandbox paper position."})
            write_audit_event("sandbox_sell_rejected_no_position", environment="sandbox", status="blocked", details={"ticker": ticker})
            continue
        try:
            qty = _sell_quantity(pos, sell_all=sell_all, sell_quantity=sell_quantity, sell_percent=sell_percent)
            if qty > int(pos.get("net_quantity") or 0):
                raise BrokerOrderError("Sell quantity exceeds local sandbox paper position.")
            limit_price, limit_price_source, warnings = _sell_limit_price(
                pos,
                limit_source=limit_source,
                manual_limit_price=manual_limit_price,
                refresh_quote=client is None,
            )
            if client is None and not preview_only and limit_price_source == "last_buy_price_fallback":
                raise BrokerOrderError("Fresh sell quote unavailable; last-buy fallback is preview-only unless an explicit manual limit is supplied.")
            order = _preview_and_maybe_sell(
                pos,
                quantity=qty,
                limit_price=limit_price,
                limit_price_source=limit_price_source,
                warnings=warnings,
                preview_only=preview_only,
                confirm_sell=confirm_sell,
                cancel_after_place=cancel_after_place,
                client=client,
            )
            orders.append(order)
        except BrokerOrderError as exc:
            rejected.append({"ticker": ticker, "reason": str(exc)})
            write_audit_event("sandbox_sell_rejected_quantity_exceeds_position", environment="sandbox", status="blocked", details={"ticker": ticker, "reason": str(exc)})
    append_order_rows(orders)
    write_positions_outputs()
    payload = {
        **brand_metadata(),
        "generated_at": _now(),
        "environment": "sandbox",
        "status": "completed",
        "requested_tickers": requested,
        "preview_only": bool(preview_only),
        "confirm_sandbox_sell": bool(confirm_sell),
        "cancel_after_place": bool(cancel_after_place),
        "production_endpoint_used": False,
        "live_orders_placed": 0,
        "placed_count": sum(1 for item in orders if item.get("place_status") == "succeeded"),
        "preview_succeeded_count": sum(1 for item in orders if item.get("preview_status") == "succeeded"),
        "failed_count": sum(1 for item in orders if item.get("preview_status") == "failed" or item.get("place_status") == "failed"),
        "orders": orders,
        "rejected": rejected,
    }
    paths = write_sell_outputs(payload)
    payload["output_paths"] = paths
    email_result = {"success": True, "sent": False, "dry_run": True, "error_message": None}
    if send_email:
        subject = sell_subject(payload)
        text = render_sell_text(payload)
        html_body = render_sell_html(payload)
        email_result = Emailer(cfg).send_email(subject, text, dry_run=dry_run, html_body=html_body, plain_text=text, inline_images=_sell_inline_images(payload))
        write_audit_event("sandbox_sell_email_sent", environment="sandbox", status="succeeded" if email_result.get("success") else "failed", details={"subject": subject, "sent": bool(email_result.get("sent"))})
    payload["email_result"] = redact(email_result)
    write_sell_outputs(payload)
    return payload


def _preview_and_maybe_sell(
    position: dict[str, Any],
    *,
    quantity: int,
    limit_price: float,
    limit_price_source: str,
    warnings: list[str],
    preview_only: bool,
    confirm_sell: bool,
    cancel_after_place: bool,
    client: Any | None,
) -> dict[str, Any]:
    ticker = str(position.get("ticker") or "").upper()
    qavorel_order_id = new_qavorel_order_id()
    client_order_id = _client_order_id(ticker)
    row: dict[str, Any] = {
        "qavorel_order_id": qavorel_order_id,
        "client_order_id": client_order_id,
        "ticket": {
            "ticker": ticker,
            "company_name": "",
            "source_section": "Sandbox Paper Position",
            "signal": "",
            "setup_type": "Sandbox Sell To Close",
            "readiness_badge": "Sandbox Sell",
            "current_price": limit_price,
            "entry_low": limit_price,
            "entry_high": limit_price,
            "target_1": limit_price,
            "target_2": limit_price,
            "invalidation": limit_price,
            "reward_risk": None,
            "quantity": quantity,
            "order_action": "SELL",
            "order_type": "LIMIT",
            "limit_price": limit_price,
            "limit_price_source": limit_price_source,
            "market_session": "REGULAR",
            "order_term": "GOOD_FOR_DAY",
            "environment": "sandbox",
            "sell_quote_provider": "yfinance" if str(limit_price_source).startswith("fresh_quote") else "local_ledger",
            "sell_quote_freshness": "fresh" if str(limit_price_source).startswith("fresh_quote") else "fallback",
            "sell_limit_source": limit_price_source,
            "sell_price_confidence": "high" if str(limit_price_source).startswith("fresh_quote") or limit_price_source == "manual" else "low",
            "quantity_mode": "fixed_shares",
            "requested_quantity": quantity,
            "quantity_source": "user_cli_flag",
            "position_notional": round(float(quantity) * float(limit_price), 2),
            "fill_status": "previewed",
            "fill_assumption": "Sandbox orders are assumed filled locally for paper-performance tracking. E*TRADE sandbox responses may be canned.",
        },
        "preview_status": "not_requested",
        "place_status": "not_requested",
        "cancel_status": "not_requested",
        "warnings": warnings,
    }
    preflight = _preflight_errors()
    if preflight:
        row["preview_status"] = "not_requested"
        row["place_status"] = "blocked"
        row["error"] = "; ".join(preflight)
        return row
    config = _sell_etrade_config(confirm_sell=confirm_sell and not preview_only)
    order_ticket = ETradeOrderTicket(
        symbol=ticker,
        quantity=quantity,
        limit_price=limit_price,
        order_action="SELL",
        price_type="LIMIT",
        security_type="EQ",
        market_session="REGULAR",
        order_term="GOOD_FOR_DAY",
        client_order_id=client_order_id,
    )
    try:
        active = client or ETradeClient(config)
        account_id_key = resolve_account_id_key(environment="sandbox", required=True)
        write_audit_event("sandbox_sell_preview_requested", environment="sandbox", status="requested", details={"ticker": ticker, "quantity": quantity, "limit_price": limit_price, "qavorel_order_id": qavorel_order_id})
        preview = preview_order(active, account_id_key, order_ticket, config)
        row["preview_status"] = "succeeded" if preview.preview_id else "failed"
        row["preview_id"] = preview.preview_id
        row["preview_response"] = redact(preview.raw)
        if not preview.preview_id:
            raise BrokerSafetyError("Sandbox sell preview did not return previewId.")
        write_audit_event("sandbox_sell_preview_succeeded", environment="sandbox", status="succeeded", details={"ticker": ticker, "quantity": quantity, "limit_price": limit_price, "qavorel_order_id": qavorel_order_id})
        if preview_only or not confirm_sell:
            row["place_status"] = "skipped_preview_only" if preview_only else "blocked_missing_confirmation"
            return redact(row)
        write_audit_event("sandbox_sell_place_requested", environment="sandbox", status="requested", details={"ticker": ticker, "quantity": quantity, "limit_price": limit_price, "qavorel_order_id": qavorel_order_id})
        placed = place_order(active, account_id_key, order_ticket, preview_id=str(preview.preview_id), preview_fingerprint=ticket_preview_fingerprint(order_ticket), config={**config, "kill_switch_enabled": False})
        row["place_status"] = "succeeded"
        row["place_response"] = redact(placed)
        row["order_id"] = extract_order_id(placed)
        fill = poll_order_fill(active, account_id_key, str(row.get("order_id") or ""), requested_quantity=quantity, sleep_seconds=0)
        row["fill_status"] = fill.get("fill_status")
        row["filled_quantity"] = fill.get("filled_quantity")
        row["average_fill_price"] = fill.get("average_fill_price")
        row["broker_status"] = fill.get("broker_status")
        write_audit_event("sandbox_sell_place_succeeded", environment="sandbox", status="succeeded", details={"ticker": ticker, "quantity": quantity, "limit_price": limit_price, "qavorel_order_id": qavorel_order_id, "sandbox_order_id": row.get("order_id")})
        if cancel_after_place:
            cancelled = cancel_order(active, account_id_key, str(row.get("order_id") or ""), config=config)
            row["cancel_status"] = "succeeded"
            row["cancel_response"] = redact(cancelled)
    except Exception as exc:
        if row.get("preview_status") != "succeeded":
            row["preview_status"] = "failed"
            write_audit_event("sandbox_sell_preview_failed", environment="sandbox", status="failed", details={"ticker": ticker, "error": str(exc)})
        else:
            row["place_status"] = "failed"
            write_audit_event("sandbox_sell_place_failed", environment="sandbox", status="failed", details={"ticker": ticker, "error": str(exc)})
        row["error"] = f"{type(exc).__name__}: {exc}"
    return redact(row)


def write_sell_outputs(payload: dict[str, Any]) -> dict[str, str]:
    OUT.mkdir(parents=True, exist_ok=True)
    safe = redact(payload)
    SELL_JSON.write_text(json.dumps(safe, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    SELL_HTML.write_text(render_sell_html(safe), encoding="utf-8")
    SELL_EMAIL_HTML.write_text(render_sell_html(safe), encoding="utf-8")
    return {"json": str(SELL_JSON), "html": str(SELL_HTML), "email_html": str(SELL_EMAIL_HTML)}


def sell_subject(payload: dict[str, Any]) -> str:
    date = str(payload.get("generated_at") or _now())[:10]
    placed = int(payload.get("placed_count") or 0)
    if payload.get("preview_only"):
        return f"{PRODUCT_BRAND} Sandbox Paper Sell Preview - {int(payload.get('preview_succeeded_count') or 0)} Previewed - {date}"
    if placed:
        return f"{PRODUCT_BRAND} Sandbox Paper Sell Orders - {placed} Placed - {date}"
    return f"{PRODUCT_BRAND} Sandbox Paper Sell Orders - None Placed - {date}"


def render_sell_text(payload: dict[str, Any]) -> str:
    return _sell_contract(payload).plain_text_body


def render_sell_html(payload: dict[str, Any]) -> str:
    return _sell_contract(payload).html_body


def _sell_inline_images(payload: dict[str, Any]) -> list[dict[str, Any]]:
    return _sell_contract(payload).inline_images


def _sell_contract(payload: dict[str, Any]) -> Any:
    placed = [item for item in payload.get("orders", []) if item.get("place_status") == "succeeded"]
    cards = "".join(order_card(item, index=idx, sell=True) for idx, item in enumerate(placed, start=1))
    skipped = "".join(f"<li>{html.escape(str(item.get('ticker')))} - {html.escape(str(item.get('reason')))}</li>" for item in payload.get("rejected", []))
    sections = [
        EmailSection(
            "Sell Summary",
            (
                "<table>"
                f"<tr><th>Requested tickers</th><td>{html.escape(', '.join(payload.get('requested_tickers', [])) or 'None')}</td></tr>"
                f"<tr><th>Placed count</th><td>{int(payload.get('placed_count') or 0)}</td></tr>"
                f"<tr><th>Preview succeeded count</th><td>{int(payload.get('preview_succeeded_count') or 0)}</td></tr>"
                f"<tr><th>Failed count</th><td>{int(payload.get('failed_count') or 0)}</td></tr>"
                "</table>"
            ),
            text=f"Requested tickers: {', '.join(payload.get('requested_tickers', [])) or 'None'}\nPlaced: {payload.get('placed_count') or 0}",
            section_id="sell_summary",
        ),
        EmailSection("Sandbox Sell Orders", cards or "<p>No eligible sandbox sell orders were placed.</p>", text="Sandbox sell order rows are listed in the HTML email.", section_id="sell_orders"),
    ]
    if skipped:
        sections.append(EmailSection("Skipped", f"<ul>{skipped}</ul>", text="\n".join(f"- {item.get('ticker')} - {item.get('reason')}" for item in payload.get("rejected", [])), section_id="skipped"))
    return build_contract(
        email_kind="sandbox_order_sell",
        subject=sell_subject(payload),
        hero_title="Sandbox Paper Sell Orders",
        hero_subtitle="Sandbox sell-to-close workflow. No production or live orders were placed.",
        generated_at=str(payload.get("generated_at") or _now()),
        summary_metrics=[
            {"label": "Placed", "value": int(payload.get("placed_count") or 0)},
            {"label": "Previewed", "value": int(payload.get("preview_succeeded_count") or 0)},
            {"label": "Failed", "value": int(payload.get("failed_count") or 0)},
            {"label": "Live Orders", "value": 0},
        ],
        main_sections=sections,
        source_confidence=source_confidence_from_payload(payload, broker=True),
        safety_status=safety_from_payload(payload, kind="sandbox_order_sell"),
        report_status=report_status_from_payload(payload, attachments_enabled=False),
        attachments_enabled=False,
        environment="sandbox",
    )


def _sell_card(item: dict[str, Any], index: int) -> str:
    ticket = item.get("ticket", {})
    rows = "".join(
        f"<tr><th>{html.escape(label)}</th><td>{html.escape(str(value))}</td></tr>"
        for label, value in [
            ("Quantity", ticket.get("quantity")),
            ("Limit", f"${float(ticket.get('limit_price') or 0):.2f}"),
            ("Preview", item.get("preview_status")),
            ("Sandbox Sell", item.get("place_status")),
            ("Qavorel Order ID", item.get("qavorel_order_id")),
            ("Sandbox Order ID", item.get("order_id") or "unavailable"),
            ("Sell Quote", f"{ticket.get('sell_quote_provider') or 'unavailable'} / {ticket.get('sell_quote_freshness') or 'unknown'}"),
            ("Sell Price Confidence", ticket.get("sell_price_confidence") or "unknown"),
            ("Quantity Mode", ticket.get("quantity_mode") or "fixed_shares"),
        ]
    )
    return f"<section class='card'><h2>{index}. {html.escape(str(ticket.get('ticker') or ''))}</h2><table>{rows}</table></section>"


def _sell_quantity(position: dict[str, Any], *, sell_all: bool, sell_quantity: int | None, sell_percent: float | None) -> int:
    held = int(position.get("net_quantity") or 0)
    if held <= 0:
        raise BrokerOrderError("No local sandbox position.")
    if sell_quantity is not None:
        qty = int(sell_quantity)
    elif sell_percent is not None:
        qty = max(1, math.floor(held * (float(sell_percent) / 100.0)))
    else:
        qty = held
    if qty <= 0:
        raise BrokerOrderError("Sell quantity must be positive.")
    if qty > held:
        raise BrokerOrderError("Sell quantity exceeds local sandbox paper position.")
    return qty


def _sell_limit_price(position: dict[str, Any], *, limit_source: str, manual_limit_price: float | None, refresh_quote: bool = True) -> tuple[float, str, list[str]]:
    source = str(limit_source or "current-price")
    warnings: list[str] = []
    if source == "manual":
        if manual_limit_price is None or float(manual_limit_price) <= 0:
            raise BrokerOrderError("--sandbox-paper-sell-limit-price is required for manual sell limit source.")
        return round(float(manual_limit_price), 2), "manual", warnings
    ticker = str(position.get("ticker") or "").upper().strip()
    if source in {"current-price", "bid", "last"} and refresh_quote:
        quote = _fetch_etrade_sell_quote(ticker)
        if quote:
            if source == "bid" and quote.get("bid"):
                return round(float(quote["bid"]), 2), "fresh_quote_bid_etrade", warnings
            if source in {"current-price", "last"} and quote.get("last_price"):
                return round(float(quote["last_price"]), 2), "fresh_quote_last_etrade", warnings
            if quote.get("last_price"):
                return round(float(quote["last_price"]), 2), "fresh_quote_last_etrade", warnings
        warnings.append("Delayed yfinance quotes are refused for order pricing.")
    fallback = position.get("last_buy_price") or position.get("average_buy_price")
    if fallback is None:
        raise BrokerOrderError("No quote or local buy price available for sell limit.")
    warnings.append("Quote unavailable; used local sandbox paper last buy price as sell limit.")
    return round(float(fallback), 2), "last_buy_price_fallback", warnings


def _fetch_etrade_sell_quote(ticker: str) -> dict[str, float] | None:
    if not ticker:
        return None
    try:
        from projects.alphahunter.providers.etrade_market_data_provider import ETradeMarketDataProvider
        from .quote_freshness import classify_quote_freshness

        payload = ETradeMarketDataProvider({"etrade_market_data": {"enabled": True, "environment": "production"}}).fetch_quotes([ticker], provider_mode="live")
        snapshots = payload.get("snapshots") or []
        if not snapshots:
            return None
        quote = snapshots[0]
        if str(quote.get("realtime_status") or "") != "realtime":
            return None
        freshness = classify_quote_freshness(
            quote_timestamp=quote.get("quote_timestamp"),
            fetched_at=quote.get("fetched_at"),
            realtime_status=quote.get("realtime_status"),
            provider=quote.get("provider") or "etrade",
        )
        if freshness.get("quote_is_stale"):
            return None
        result = {"last_price": quote.get("last_price")}
        if quote.get("bid") is not None:
            result["bid"] = quote.get("bid")
        if quote.get("ask") is not None:
            result["ask"] = quote.get("ask")
        return result
    except Exception:
        return None


def _fetch_yfinance_sell_quote(ticker: str) -> dict[str, float] | None:
    """Deprecated for order pricing. Delayed yfinance quotes are refused."""
    return None


def _sell_etrade_config(*, confirm_sell: bool) -> dict[str, Any]:
    config = load_etrade_config()
    config.update(
        {
            "enabled": True,
            "environment": "sandbox",
            "mode": "sandbox_sell",
            "allow_sandbox_preview": True,
            "allow_sandbox_place": bool(confirm_sell),
            "allow_sandbox_sell_to_close": True,
            "allow_live_place": False,
            "allow_production_preview": False,
            "allow_market_orders": False,
            "allow_options": False,
            "allow_short_selling": False,
        }
    )
    return config


def _preflight_errors() -> list[str]:
    errors: list[str] = []
    cfg = _sell_etrade_config(confirm_sell=False)
    if cfg.get("environment") != "sandbox":
        errors.append("E*TRADE environment must be sandbox.")
    if cfg.get("allow_live_place") or cfg.get("allow_production_preview"):
        errors.append("Production/live order capability must be disabled.")
    creds = credentials_from_env()
    if not creds.get("consumer_key") or not creds.get("consumer_secret"):
        errors.append("E*TRADE sandbox API key/secret are missing.")
    token = load_token()
    if not token:
        errors.append("Sandbox OAuth access token is missing.")
    elif token.environment != "sandbox":
        errors.append("Loaded E*TRADE token is not sandbox.")
    return errors


def _tickers(value: str | list[str]) -> list[str]:
    raw = value.split(",") if isinstance(value, str) else value
    return [str(item).strip().upper() for item in raw if str(item).strip()]


def _number(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).replace("$", "").replace(",", "").strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        match = re.search(r"-?\d+(?:\.\d+)?", text)
        return float(match.group(0)) if match else None


def _client_order_id(ticker: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%m%d%H%M%S")
    clean = "".join(ch for ch in ticker.upper() if ch.isalnum())[:5]
    return f"QAVS{clean}{stamp}"[:20]


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
