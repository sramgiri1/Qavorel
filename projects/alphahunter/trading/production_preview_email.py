"""Email rendering for production preview-only runs."""

from __future__ import annotations

import html
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from projects.alphahunter.automation.email_system.email_cards import order_card
from projects.alphahunter.automation.email_system.email_contract import build_contract
from projects.alphahunter.automation.email_system.email_context import report_status_from_payload, safety_from_payload, source_confidence_from_payload
from projects.alphahunter.automation.email_system.email_types import EmailSection
from projects.alphahunter.branding.brand import PRODUCT_BRAND, brand_metadata
from projects.alphahunter.broker.broker_redaction import redact

OUT = Path("projects/alphahunter/output/trading/production_preview")


def production_preview_subject(payload: dict[str, Any]) -> str:
    date = str(payload.get("generated_at") or datetime.utcnow().date().isoformat())[:10]
    previewed = int(payload.get("preview_succeeded_count") or 0)
    profile = str(payload.get("profile") or "")
    if profile == "live-canary-dry-run":
        return f"{PRODUCT_BRAND} Live Canary Dry Run - No Live Order Placed - {date}"
    if profile == "prod-preview-drill-1":
        return f"{PRODUCT_BRAND} Production Preview Drill - {'Passed' if previewed else 'Failed'} - {date}"
    if previewed:
        return f"{PRODUCT_BRAND} Production Preview - {previewed} Previewed - {date}"
    return f"{PRODUCT_BRAND} Production Preview - Failed - {date}"


def render_production_preview_text(payload: dict[str, Any]) -> str:
    return _production_preview_contract(payload).plain_text_body


def render_production_preview_html(payload: dict[str, Any]) -> str:
    return _production_preview_contract(payload).html_body


def write_production_preview_email_preview(payload: dict[str, Any]) -> dict[str, str]:
    OUT.mkdir(parents=True, exist_ok=True)
    safe = {**brand_metadata(), **redact(payload)}
    html_path = OUT / "latest_production_preview_email.html"
    text_path = OUT / "latest_production_preview_email.txt"
    html_path.write_text(render_production_preview_html(safe), encoding="utf-8")
    text_path.write_text(render_production_preview_text(safe), encoding="utf-8")
    return {"production_preview_email_html": str(html_path), "production_preview_email_text": str(text_path)}


def production_preview_inline_images(payload: dict[str, Any]) -> list[dict[str, Any]]:
    return _production_preview_contract(payload).inline_images


def _production_preview_contract(payload: dict[str, Any]) -> Any:
    safe = redact(payload)
    ticket = safe.get("ticket") if isinstance(safe.get("ticket"), dict) else {}
    profile = str(safe.get("profile") or "")
    title = "Live Canary Dry Run" if profile == "live-canary-dry-run" else "Production Preview Drill" if profile == "prod-preview-drill-1" else "Production Preview"
    order_payload = {"ticket": ticket, "preview_status": safe.get("preview_status"), "place_status": "not_called", "qavorel_order_id": safe.get("qavorel_order_id")}
    candidate_html = order_card(order_payload, index=1) if ticket else "<p>No production preview was completed.</p>"
    messages = "".join(f"<li>{html.escape(str(item))}</li>" for item in (safe.get("broker_messages") or [])[:8])
    errors = "".join(f"<li>{html.escape(str(item))}</li>" for item in (safe.get("errors") or [])[:8])
    warnings = "".join(f"<li>{html.escape(str(item))}</li>" for item in (safe.get("warnings") or [])[:8])
    sections = [
        EmailSection("Previewed Candidate", candidate_html, text=f"Ticker: {ticket.get('ticker') or 'None'}\nPreview status: {safe.get('preview_status')}", section_id="previewed_candidate"),
        EmailSection(
            "No-Place Enforcement",
            (
                "<table>"
                f"<tr><th>Production place called</th><td>{str(bool(safe.get('production_place_called', False))).lower()}</td></tr>"
                f"<tr><th>Live order placed</th><td>{str(bool(safe.get('live_order_placed', False))).lower()}</td></tr>"
                "<tr><th>Order type</th><td>LIMIT</td></tr>"
                "</table><p>This was a production preview only. No production order was placed.</p>"
            ),
            text="Production place called: false\nLive order placed: false\nThis was a production preview only. No production order was placed.",
            section_id="no_place_enforcement",
        ),
    ]
    if messages:
        sections.append(EmailSection("Broker Messages", f"<ul>{messages}</ul>", text="\n".join(str(item) for item in (safe.get("broker_messages") or [])[:8]), section_id="broker_messages"))
    if warnings:
        sections.append(EmailSection("Warnings", f"<ul>{warnings}</ul>", text="\n".join(str(item) for item in (safe.get("warnings") or [])[:8]), section_id="warnings"))
    if errors:
        sections.append(EmailSection("Errors", f"<ul>{errors}</ul>", text="\n".join(str(item) for item in (safe.get("errors") or [])[:8]), section_id="errors"))
    return build_contract(
        email_kind="production_preview",
        subject=production_preview_subject(safe),
        hero_title=title,
        hero_subtitle="Production preview only. No production order was placed.",
        generated_at=str(safe.get("generated_at") or datetime.utcnow().replace(microsecond=0).isoformat() + "Z"),
        summary_metrics=[
            {"label": "Previewed", "value": int(safe.get("preview_succeeded_count") or 0)},
            {"label": "Quantity", "value": ticket.get("quantity") or safe.get("quantity") or 1},
            {"label": "Place Called", "value": "false"},
            {"label": "Live Orders", "value": 0},
        ],
        main_sections=sections,
        source_confidence=source_confidence_from_payload({"orders": [order_payload], **safe}, broker=True),
        safety_status=safety_from_payload(safe, kind="production_preview"),
        report_status=report_status_from_payload(safe, attachments_enabled=False),
        attachments_enabled=False,
        environment="production_preview_only",
    )


def _money(value: Any) -> str:
    try:
        return f"${float(value):.2f}"
    except (TypeError, ValueError):
        return str(value or "")
