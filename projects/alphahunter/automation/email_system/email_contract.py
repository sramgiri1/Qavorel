"""Build Qavorel email contracts from workflow payloads."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from projects.alphahunter.branding.brand import PRODUCT_BRAND

from .email_branding import brand_asset_role, email_inline_images
from .email_sections import report_status_section, safety_status_section, source_confidence_section
from .email_subjects import ensure_test_prefix
from .email_types import EMAIL_KINDS, EmailSection, QavorelEmailContract


DEFAULT_DISCLAIMER = (
    "Qavorel outputs are research workflow support only and are not investment advice. "
    "Manual review is required before any trading decision."
)


def build_contract(
    *,
    email_kind: str,
    subject: str,
    hero_title: str,
    hero_subtitle: str = "",
    profile_name: str = "",
    generated_at: str | None = None,
    preheader: str = "",
    summary_metrics: list[dict[str, Any]] | None = None,
    main_sections: list[EmailSection] | None = None,
    source_confidence: dict[str, Any] | None = None,
    safety_status: dict[str, Any] | None = None,
    report_status: dict[str, Any] | None = None,
    footer_disclaimer: str = DEFAULT_DISCLAIMER,
    test_mode: bool = False,
    attachments_enabled: bool = False,
    environment: str | None = None,
) -> QavorelEmailContract:
    if email_kind not in EMAIL_KINDS:
        raise ValueError(f"Unregistered Qavorel email kind: {email_kind}")
    generated_at = generated_at or _now()
    role = brand_asset_role(email_kind)
    subject = ensure_test_prefix(subject, test_mode=test_mode)
    sections = list(main_sections or [])
    source_payload = source_confidence or _default_source_confidence(email_kind)
    safety_payload = safety_status or _default_safety(email_kind)
    report_payload = report_status or {"attachments_enabled": attachments_enabled, "status": "Reports written locally."}
    sections.extend(
        [
            source_confidence_section(source_payload),
            safety_status_section(safety_payload),
            report_status_section(report_payload),
        ]
    )
    contract = QavorelEmailContract(
        email_kind=email_kind,
        profile_name=profile_name,
        subject=subject,
        preheader=preheader or hero_subtitle or hero_title,
        generated_at=generated_at,
        brand_asset_role=role,
        hero_title=hero_title,
        hero_subtitle=hero_subtitle,
        summary_metrics=list(summary_metrics or []),
        main_sections=sections,
        source_confidence=source_payload,
        safety_status=safety_payload,
        report_status=report_payload,
        footer_disclaimer=footer_disclaimer,
        test_mode=test_mode,
        attachments_enabled=attachments_enabled,
        inline_images=email_inline_images(email_kind),
        environment=environment,
    )
    from .email_plain_text import render_contract_text
    from .email_renderer import render_contract_html
    from .email_quality import check_contract

    contract.plain_text_body = render_contract_text(contract)
    contract.html_body = render_contract_html(contract)
    contract.quality_check = check_contract(contract)
    return contract


def _default_source_confidence(email_kind: str) -> dict[str, Any]:
    return {
        "quote": {"provider": "not evaluated", "freshness": "not evaluated", "fetched_at": "not evaluated"},
        "news": {"provider": "not evaluated", "status": "not evaluated", "gate_impact": "not evaluated"},
        "setup": {"source": "not evaluated", "plan_source": "not evaluated"},
        "broker": {"actions": "none"},
    }


def _default_safety(email_kind: str) -> dict[str, Any]:
    if email_kind in {"sandbox_order_buy", "sandbox_order_sell"}:
        return {
            "environment": "sandbox",
            "production_endpoint_used": False,
            "live_orders_placed": 0,
            "preview_before_place": "yes",
            "quantity_source": "user-requested fixed shares",
        }
    if email_kind == "production_preview":
        return {"environment": "production preview-only", "production_place_called": False, "live_order_placed": False}
    if email_kind == "failure_alert":
        return {"failed_closed": True, "production_endpoint_used": False, "live_orders_placed": 0}
    return {"workflow": "research only", "production_live_orders_placed": 0, "broker_actions": "none"}


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
