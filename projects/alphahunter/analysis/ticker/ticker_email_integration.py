"""Global email contract integration for ticker analysis."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from projects.alphahunter.automation.email_system.email_contract import build_contract
from projects.alphahunter.automation.email_system.email_types import EmailSection
from projects.alphahunter.automation.emailer import Emailer
from projects.alphahunter.automation.email_system.email_quality import check_contract

from .ticker_attachment_packaging import attachment_paths, build_attachment_package, inline_images, policy_from_request
from projects.alphahunter.analysis.semantics.precision_policy import display_price


def build_ticker_analysis_email(payload: dict[str, Any], *, attachments_enabled: bool = False, attachment_manifest: dict[str, Any] | None = None) -> Any:
    symbol = payload.get("ticker_resolution", {}).get("resolved_symbol") or payload.get("input")
    setup = payload.get("setup_plan", {})
    quote = payload.get("quote", {})
    verdict = payload.get("verdict", {})
    validation = payload.get("ticker_validation_status", {}) if isinstance(payload.get("ticker_validation_status"), dict) else {}
    semantics = payload.get("decision_semantics", {}) if isinstance(payload.get("decision_semantics"), dict) else {}
    precision = semantics.get("precision_policy", {}) if isinstance(semantics.get("precision_policy"), dict) else {}
    rr = semantics.get("reward_risk_framework", {}) if isinstance(semantics.get("reward_risk_framework"), dict) else {}
    stops = semantics.get("stop_framework", {}) if isinstance(semantics.get("stop_framework"), dict) else {}
    event = semantics.get("event_reaction", {}) if isinstance(semantics.get("event_reaction"), dict) else {}
    source = payload.get("source_confidence", {})
    safety = payload.get("safety_status", {})
    report = payload.get("output_paths", {})
    manifest = attachment_manifest or payload.get("attachment_manifest") or {}
    tearsheet = payload.get("tearsheet", {}) if isinstance(payload.get("tearsheet"), dict) else {}
    inline_cid = tearsheet.get("content_id")
    chart = ""
    if inline_cid and manifest.get("policy", {}).get("inline_tearsheet", True):
        chart = f"<p><img src='cid:{inline_cid}' alt='Qavorel ticker-analysis combined tear sheet' style='display:block;width:100%;max-width:760px;height:auto;border:1px solid #e5e7eb;border-radius:10px;background:#fff;margin:8px 0'></p>"
    attachment_names = [item.get("filename") for item in manifest.get("attachments", []) if item.get("attached", True)]
    attachment_copy = "Attachments: " + ", ".join(str(name) for name in attachment_names) if attachment_names else "Attachments: disabled; report written locally."
    attached_roles = [str(item.get("role") or "") for item in manifest.get("attachments", []) if item.get("attached", True)]
    if "pdf_report" in attached_roles and "self_contained_html" in attached_roles:
        policy_label = "combined tear sheet, portable PDF report, and self-contained HTML report attached"
    elif "pdf_report" in attached_roles:
        policy_label = "combined tear sheet and portable PDF report attached"
    elif "self_contained_html" in attached_roles:
        policy_label = "combined tear sheet and self-contained HTML report attached"
    else:
        policy_label = "attachments enabled" if attachments_enabled else "attachments disabled; report written locally"
    rows = {
        "Ticker": symbol,
        "Validation Status": validation.get("validation_status") or "Unavailable",
        "First Failed Rule": validation.get("first_failed_rule") or "None",
        "Trend View": semantics.get("trend_view") or verdict.get("overall_label"),
        "Trade Action": semantics.get("trade_action") or verdict.get("setup_action"),
        "Execution Readiness": semantics.get("execution_readiness") or verdict.get("execution_readiness"),
        "Current": display_price(quote.get("current_price"), precision, "current_price"),
        "Entry": _entry(setup, precision),
        "Targets": _targets(setup, precision),
        "Tactical Stop": display_price((stops.get("tactical_stop") or {}).get("level"), precision, "tactical_invalidation"),
        "Structural Invalidation": display_price((stops.get("structural_invalidation") or {}).get("level") or setup.get("invalidation_level"), precision, "structural_invalidation"),
        "R/R Basis": rr.get("displayed_rr_basis"),
        "Swing R/R": rr.get("rr_to_target_1_tactical") or rr.get("rr_to_target_1_swing") or "Unavailable",
        "Structural R/R to T1": rr.get("rr_to_target_1_structural") or "Unavailable",
        "Event Reaction": event.get("post_event_risk_label") or "Unavailable",
        "Market": payload.get("market_sentiment", {}).get("market_regime_label"),
        "Sector": payload.get("sector_sentiment", {}).get("sector_regime_label"),
        "News": semantics.get("news_reaction_state") or payload.get("news_catalyst", {}).get("news_gate_status"),
        "Manual Review Required": "Yes" if validation.get("manual_review_required") else "No",
        "No Orders Placed": "Yes",
    }
    table = "".join(f"<tr><th>{key}</th><td>{value if value is not None else 'Unavailable'}</td></tr>" for key, value in rows.items())
    section = EmailSection("Ticker Summary", f"<table>{table}</table>{chart}<p>{attachment_copy}</p>", text=f"{symbol} ticker analysis summary.", section_id="ticker_summary")
    subject_suffix = " - Validation Failed" if validation.get("validation_status") == "failed" else ""
    contract = build_contract(
        email_kind="ticker_analysis",
        profile_name="ticker-analysis",
        subject=f"Qavorel Ticker Analysis - {symbol}{subject_suffix}",
        hero_title=f"Ticker Analysis - {symbol}",
        hero_subtitle=str(validation.get("validation_summary") or verdict.get("overall_label") or "Qavorel research view"),
        summary_metrics=[
            {"label": "Overall", "value": verdict.get("overall_label")},
            {"label": "Validation", "value": validation.get("validation_status") or "Unavailable"},
            {"label": "Action", "value": semantics.get("trade_action") or verdict.get("setup_action") or setup.get("readiness_status")},
            {"label": "Price", "value": display_price(quote.get("current_price"), precision, "current_price")},
            {"label": "R/R Basis", "value": rr.get("displayed_rr_basis")},
        ],
        main_sections=[section],
        source_confidence=source,
        safety_status=safety,
        report_status={
            "status": "Full ticker report written locally.",
            "html_report": Path(str(report.get("html") or "")).name if report.get("html") else "not written",
            "attachments_enabled": attachments_enabled,
            "attachment_policy": policy_label,
            "attachment_names": attachment_names,
        },
        attachments_enabled=attachments_enabled,
    )
    extra_inline = inline_images(manifest)
    if extra_inline:
        contract.inline_images.extend(extra_inline)
        from projects.alphahunter.automation.email_system.email_plain_text import render_contract_text
        from projects.alphahunter.automation.email_system.email_renderer import render_contract_html

        contract.plain_text_body = render_contract_text(contract)
        contract.html_body = render_contract_html(contract)
        contract.quality_check = check_contract(contract)
    return contract


def write_and_maybe_send_email(
    payload: dict[str, Any],
    *,
    output_dir: Path,
    config: dict[str, Any],
    send: bool,
    dry_run: bool = False,
    request: Any | None = None,
) -> dict[str, Any]:
    policy = policy_from_request(request) if request is not None else None
    if policy is None:
        from .ticker_attachment_packaging import TickerAttachmentPolicy

        policy = TickerAttachmentPolicy(attachments_enabled=False)
    manifest = build_attachment_package(payload, output_dir, policy)
    payload["attachment_manifest"] = manifest
    contract = build_ticker_analysis_email(payload, attachments_enabled=policy.attachments_enabled, attachment_manifest=manifest)
    email_path = output_dir / "latest_ticker_analysis_email.html"
    email_path.write_text(contract.html_body, encoding="utf-8")
    attachments = attachment_paths(manifest)
    result = {
        "success": True,
        "sent": False,
        "dry_run": True,
        "html_path": str(email_path),
        "quality": contract.quality_check,
        "attached_attachments": [str(path) for path in attachments],
        "attachment_manifest": manifest,
        "attachment_manifest_json": str(output_dir / "latest_ticker_attachment_manifest.json"),
        "attachment_manifest_html": str(output_dir / "latest_ticker_attachment_manifest.html"),
    }
    if send:
        result = Emailer(config).send_email(
            contract.subject,
            contract.plain_text_body,
            attachments,
            dry_run=dry_run,
            html_body=contract.html_body,
            plain_text=contract.plain_text_body,
            inline_images=contract.inline_images,
        )
        result["html_path"] = str(email_path)
        result["quality"] = contract.quality_check
        result["attachment_manifest"] = manifest
        result["attachment_manifest_json"] = str(output_dir / "latest_ticker_attachment_manifest.json")
        result["attachment_manifest_html"] = str(output_dir / "latest_ticker_attachment_manifest.html")
    return result


def _entry(setup: dict[str, Any], precision: dict[str, Any] | None = None) -> str:
    if setup.get("ideal_entry_low") is None or setup.get("ideal_entry_high") is None:
        return "Setup not available"
    return f"{display_price(setup.get('ideal_entry_low'), precision, 'ideal_entry_low')} - {display_price(setup.get('ideal_entry_high'), precision, 'ideal_entry_high')}"


def _targets(setup: dict[str, Any], precision: dict[str, Any] | None = None) -> str:
    if setup.get("target_1") is None:
        return "Unavailable"
    return f"{display_price(setup.get('target_1'), precision, 'target_1')} / {display_price(setup.get('target_2'), precision, 'target_2')}"
