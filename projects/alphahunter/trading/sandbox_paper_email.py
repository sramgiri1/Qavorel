"""Dedicated sandbox paper order email rendering."""

from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.automation.email_system.email_cards import order_card
from projects.alphahunter.automation.email_system.email_contract import build_contract
from projects.alphahunter.automation.email_system.email_context import report_status_from_payload, safety_from_payload, source_confidence_from_payload
from projects.alphahunter.automation.email_system.email_labels import human_label
from projects.alphahunter.automation.email_system.email_types import EmailSection
from projects.alphahunter.branding.brand import PRODUCT_BRAND

OUT = Path("projects/alphahunter/output/trading/sandbox_paper")


def sandbox_order_subject(payload: dict[str, Any]) -> str:
    date = str(payload.get("generated_at") or _now())[:10]
    prefix = f"{PRODUCT_BRAND} Sandbox Paper Orders"
    if payload.get("mode_label") == "earnings_calendar":
        prefix = f"{PRODUCT_BRAND} Sandbox Paper Orders - Earnings Calendar Mode"
    if payload.get("preview_only"):
        return f"{prefix} Preview - {int(payload.get('preview_succeeded_count') or 0)} Previewed - {date}"
    placed = int(payload.get("placed_count") or 0)
    if placed:
        requested = int(payload.get("execution_requested_count") or 0)
        built = int(payload.get("execution_built_count") or 0)
        if requested and built and placed < requested:
            return f"{prefix} - Partial Batch - {placed} of {requested} Placed - {date}"
        return f"{prefix} - {placed} Placed - {date}"
    requested = int(payload.get("execution_requested_count") or 0)
    built = int(payload.get("execution_built_count") or 0)
    if requested and built:
        return f"{prefix} - 0 Placed - {built} of {requested} Eligible - {date}"
    return f"{prefix} - None Placed - {date}"


def render_sandbox_order_text(payload: dict[str, Any]) -> str:
    return _sandbox_order_contract(payload).plain_text_body


def render_sandbox_order_html(payload: dict[str, Any]) -> str:
    return _sandbox_order_contract(payload).html_body


def write_sandbox_order_email_preview(payload: dict[str, Any]) -> dict[str, str]:
    OUT.mkdir(parents=True, exist_ok=True)
    html_body = render_sandbox_order_html(payload)
    text_body = render_sandbox_order_text(payload)
    html_path = OUT / "latest_sandbox_paper_email.html"
    text_path = OUT / "latest_sandbox_paper_email.txt"
    html_path.write_text(html_body, encoding="utf-8")
    text_path.write_text(text_body, encoding="utf-8")
    return {"html": str(html_path), "text": str(text_path)}


def sandbox_order_inline_images(payload: dict[str, Any]) -> list[dict[str, Any]]:
    return _sandbox_order_contract(payload).inline_images


def _sandbox_order_contract(payload: dict[str, Any]) -> Any:
    placed = [item for item in payload.get("orders", []) if item.get("place_status") == "succeeded"]
    failed = [item for item in payload.get("orders", []) if item.get("place_status") != "succeeded"]
    previewed = int(payload.get("preview_succeeded_count") or 0)
    placed_count = int(payload.get("placed_count") or 0)
    subject = sandbox_order_subject(payload)
    order_cards = "".join(order_card(item, index=index) for index, item in enumerate(placed, start=1))
    if not order_cards and payload.get("preview_only"):
        order_cards = "<p>Sandbox order previews were generated. No sandbox orders were placed because preview-only mode was enabled.</p>"
    elif not order_cards:
        order_cards = "<p>No Ready Now sandbox paper orders were placed.</p>"
    failed_rows = "\n".join(_failed_row(item) for item in failed) or "<tr><td colspan='4'>No failed preview/place rows.</td></tr>"
    sections = [
        EmailSection(
            "Order Summary",
            (
                "<table>"
                f"<tr><th>Environment</th><td>{html.escape(str(payload.get('environment') or 'sandbox'))}</td></tr>"
                f"<tr><th>Quantity per ticker</th><td>{html.escape(str(payload.get('quantity') or ''))} shares</td></tr>"
                f"<tr><th>Placed count</th><td>{placed_count}</td></tr>"
                f"<tr><th>Preview succeeded count</th><td>{previewed}</td></tr>"
                f"<tr><th>Requested orders</th><td>{html.escape(str(payload.get('execution_requested_count') or ''))}</td></tr>"
                f"<tr><th>Eligible tickets built</th><td>{html.escape(str(payload.get('execution_built_count') or ''))}</td></tr>"
                f"<tr><th>Search terminal status</th><td>{html.escape(str(payload.get('search_terminal_status') or payload.get('execution_fill_status') or ''))}</td></tr>"
                f"<tr><th>Placement release status</th><td>{html.escape(str(payload.get('placement_release_status') or ''))}</td></tr>"
                f"<tr><th>Candidates attempted</th><td>{html.escape(str((payload.get('execution_fill') or {}).get('candidates_attempted') or ''))} / {html.escape(str((payload.get('execution_fill') or {}).get('max_total_candidates') or ''))}</td></tr>"
                f"<tr><th>Skipped by news gate</th><td>{_news_gate_skipped_count(payload)}</td></tr>"
                "</table>"
            ),
            text=(
                f"Environment: {payload.get('environment') or 'sandbox'}\n"
                f"Quantity per ticker: {payload.get('quantity')} shares\n"
                f"Placed count: {placed_count}\nPreview succeeded count: {previewed}\n"
                f"Requested orders: {payload.get('execution_requested_count')}\n"
                f"Eligible tickets built: {payload.get('execution_built_count')}\n"
                f"Search terminal status: {payload.get('search_terminal_status') or payload.get('execution_fill_status')}\n"
                f"Placement release status: {payload.get('placement_release_status')}\n"
                f"Skipped by news gate: {_news_gate_skipped_count(payload)}"
            ),
            section_id="order_summary",
        ),
        EmailSection("Sandbox Orders", order_cards, text=_order_text_rows(placed), section_id="sandbox_orders"),
        EmailSection(
            "Failed / Not Placed",
            "<table><thead><tr><th>Ticker</th><th>Preview</th><th>Place</th><th>Reason</th></tr></thead>"
            f"<tbody>{failed_rows}</tbody></table>",
            text=_failed_text_rows(failed),
            section_id="failed_orders",
        ),
    ]
    return build_contract(
        email_kind="sandbox_order_buy",
        subject=subject,
        hero_title="Sandbox Paper Orders",
        hero_subtitle=f"{placed_count} placed, {previewed} previewed. Sandbox workflow only.",
        generated_at=str(payload.get("generated_at") or _now()),
        summary_metrics=[
            {"label": "Placed", "value": placed_count},
            {"label": "Previewed", "value": previewed},
            {"label": "Failed", "value": int(payload.get("failed_count") or len(failed))},
            {"label": "Quantity", "value": payload.get("quantity")},
        ],
        main_sections=sections,
        source_confidence=source_confidence_from_payload(payload, broker=True),
        safety_status=safety_from_payload(payload, kind="sandbox_order_buy"),
        report_status=report_status_from_payload(payload, attachments_enabled=False),
        attachments_enabled=False,
        environment="sandbox",
    )


def _order_text_rows(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return "No sandbox orders were placed."
    lines: list[str] = []
    for index, item in enumerate(rows, start=1):
        ticket = item.get("ticket", {})
        lines.append(
            f"{index}. {ticket.get('ticker')} - quantity {ticket.get('quantity')} - "
            f"limit {_money(ticket.get('limit_price'))} - preview {human_label(item.get('preview_status'))} - "
            f"place {human_label(item.get('place_status'))}"
        )
    return "\n".join(lines)


def _failed_text_rows(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return "No failed preview/place rows."
    return "\n".join(f"- {(item.get('ticket') or {}).get('ticker') or item.get('ticker')}: {item.get('error') or item.get('place_status') or item.get('preview_status')}" for item in rows)


def _order_card(item: dict[str, Any], index: int) -> str:
    ticket = item.get("ticket", {})
    values = [
        ("Quantity", ticket.get("quantity")),
        ("Limit", _money(ticket.get("limit_price"))),
        ("Source", ticket.get("source_section")),
        ("Preview", item.get("preview_status")),
        ("Sandbox Place", item.get("place_status")),
        ("Sandbox Order ID", item.get("order_id") or "unavailable"),
        ("Latest News Checked", "yes" if ticket.get("latest_news_checked") else "no"),
        ("News Provider", ticket.get("news_provider") or "unavailable"),
        ("Catalyst Risk", ticket.get("catalyst_risk_label") or "unavailable"),
        ("News Gate", ticket.get("news_gate_status") or "unavailable"),
        ("News Gate Override", "yes" if ticket.get("news_gate_override_used") else "no"),
        ("Quote Provider", ticket.get("quote_provider") or "unavailable"),
        ("Quote Status", ticket.get("quote_realtime_status") or "unknown"),
        ("Bid / Ask", f"{ticket.get('quote_bid') or 'unavailable'} / {ticket.get('quote_ask') or 'unavailable'}"),
        ("Spread bps", ticket.get("quote_spread_bps") if ticket.get("quote_spread_bps") is not None else "unavailable"),
        ("Limit Price Source", ticket.get("limit_price_source") or ""),
        ("Entry Quality", ticket.get("entry_timing_label") or "unknown"),
        ("Plan Source", ticket.get("plan_source") or "unknown"),
        ("Quantity Mode", ticket.get("quantity_mode") or "fixed_shares"),
        ("Position Notional", _money(ticket.get("position_notional"))),
        ("Fill Assumption", ticket.get("fill_assumption") or "sandbox assumed fill"),
    ]
    if ticket.get("latest_news_headline"):
        values.append(("Top Headline", ticket.get("latest_news_headline")))
    if ticket.get("report_date"):
        values.extend(
            [
                ("Report Date", ticket.get("report_date")),
                ("Report Time", ticket.get("report_time") or "unknown"),
                ("Final Action", ticket.get("final_action") or ""),
                ("Event Risk", ticket.get("event_risk_warning") or ""),
            ]
        )
    rows = "".join(f"<tr><th>{html.escape(label)}</th><td>{html.escape(str(value))}</td></tr>" for label, value in values)
    return f"<section class='card'><h2>{index}. {html.escape(str(ticket.get('ticker') or ''))}</h2><table>{rows}</table></section>"


def _failed_row(item: dict[str, Any]) -> str:
    ticket = item.get("ticket", {})
    return (
        "<tr>"
        f"<td>{html.escape(str(ticket.get('ticker') or item.get('ticker') or 'unknown'))}</td>"
        f"<td>{html.escape(str(item.get('preview_status') or ''))}</td>"
        f"<td>{html.escape(str(item.get('place_status') or ''))}</td>"
        f"<td>{html.escape(str(item.get('error') or ''))}</td>"
        "</tr>"
    )


def _news_gate_skipped_count(payload: dict[str, Any]) -> int:
    rows = payload.get("rejected_candidates", []) if isinstance(payload.get("rejected_candidates"), list) else []
    markers = ("news_gate", "latest_news", "catalyst")
    return sum(1 for row in rows if any(marker in str(row.get("reason") or "").lower() for marker in markers))


def _money(value: Any) -> str:
    try:
        return f"${float(value):.2f}"
    except (TypeError, ValueError):
        return str(value or "unavailable")


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
