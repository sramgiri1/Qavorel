"""Render smart profile resolution and quality reports."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import PRODUCT_BRAND, brand_text
from projects.alphahunter.branding.brand_assets import favicon_data_uri

from .profile_types import SmartProfileResolution

OUT = Path("projects/alphahunter/output/automation/smart_profiles")


def write_profile_resolution(resolution: SmartProfileResolution) -> dict[str, str]:
    OUT.mkdir(parents=True, exist_ok=True)
    payload = resolution.to_dict()
    flags = payload.get("expanded_flags") if isinstance(payload.get("expanded_flags"), dict) else {}
    payload["selection_mode"] = flags.get("selection_mode")
    payload["market_sentiment_enabled"] = bool(flags.get("market_sentiment", True))
    payload["sector_sentiment_enabled"] = bool(flags.get("sector_sentiment", True))
    payload["sentiment_risk_mode"] = flags.get("sentiment_risk_mode")
    payload["live_first_enabled"] = flags.get("selection_mode") == "live-first"
    payload["repeat_control_enabled"] = True
    payload["cache_fallback_allowed"] = True
    payload["require_live_selection_sources"] = bool(flags.get("require_live_selection_sources"))
    json_path = OUT / "latest_profile_resolution.json"
    html_path = OUT / "latest_profile_resolution.html"
    json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    html_path.write_text(render_profile_resolution_html(payload), encoding="utf-8")
    return {"profile_resolution_json": str(json_path), "profile_resolution_html": str(html_path)}


def write_profile_quality(resolution: SmartProfileResolution) -> dict[str, str]:
    OUT.mkdir(parents=True, exist_ok=True)
    payload = {
        "selected_profile": resolution.selected_profile,
        "execution_mode": resolution.execution_mode,
        "broker_environment": resolution.broker_environment,
        "live_locked": resolution.live_locked,
        "selection_mode": resolution.expanded_flags.get("selection_mode"),
        "market_sentiment_enabled": bool(resolution.expanded_flags.get("market_sentiment", True)),
        "sector_sentiment_enabled": bool(resolution.expanded_flags.get("sector_sentiment", True)),
        "sentiment_risk_mode": resolution.expanded_flags.get("sentiment_risk_mode"),
        "live_first_enabled": resolution.expanded_flags.get("selection_mode") == "live-first",
        "repeat_control_enabled": True,
        "cache_fallback_allowed": True,
        "require_live_selection_sources": bool(resolution.expanded_flags.get("require_live_selection_sources")),
        "status": "failed" if resolution.errors else "passed",
        "errors": resolution.errors,
        "warnings": resolution.warnings,
        "blocked_overrides": resolution.blocked_overrides,
        "safety_requirements": resolution.safety_requirements,
    }
    json_path = OUT / "latest_profile_quality.json"
    html_path = OUT / "latest_profile_quality.html"
    json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    html_path.write_text(render_profile_quality_html(payload), encoding="utf-8")
    return {"profile_quality_json": str(json_path), "profile_quality_html": str(html_path)}


def render_profile_resolution_html(payload: dict[str, Any]) -> str:
    flags = payload.get("expanded_flags", {}) if isinstance(payload.get("expanded_flags"), dict) else {}
    flag_rows = "".join(
        f"<tr><td>{html.escape(str(k))}</td><td>{html.escape(str(v))}</td></tr>" for k, v in sorted(flags.items())
    )
    if not flag_rows:
        flag_rows = "<tr><td colspan='2'>No expanded flags.</td></tr>"
    return brand_text(
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>{PRODUCT_BRAND} Smart Profile Resolution</title><link rel='icon' href='{favicon_data_uri()}'>"
        "<style>body{font-family:Arial,sans-serif;background:#f6f8fb;color:#111827;margin:0;padding:24px}main{max-width:1120px;margin:auto;background:white;border:1px solid #e5e7eb;border-radius:8px;padding:20px}table{width:100%;border-collapse:collapse}th,td{padding:8px;border-bottom:1px solid #e5e7eb;text-align:left;vertical-align:top}</style>"
        "</head><body><main>"
        f"<h1>{PRODUCT_BRAND} Smart Profile Resolution</h1>"
        f"<p><strong>Profile:</strong> {html.escape(str(payload.get('selected_profile') or ''))}</p>"
        f"<p><strong>Execution mode:</strong> {html.escape(str(payload.get('execution_mode') or ''))}. "
        f"<strong>Broker:</strong> {html.escape(str(payload.get('broker_environment') or ''))}. "
        f"<strong>Live locked:</strong> {html.escape(str(payload.get('live_locked')))}</p>"
        f"<p><strong>Selection mode:</strong> {html.escape(str(payload.get('selection_mode') or 'not set'))}. "
        f"<strong>Repeat control:</strong> {html.escape(str(payload.get('repeat_control_enabled')))}. "
        f"<strong>Strict live source:</strong> {html.escape(str(payload.get('require_live_selection_sources')))}</p>"
        f"<p><strong>Market sentiment:</strong> {html.escape(str(payload.get('market_sentiment_enabled')))}. "
        f"<strong>Sector sentiment:</strong> {html.escape(str(payload.get('sector_sentiment_enabled')))}. "
        f"<strong>Sentiment risk mode:</strong> {html.escape(str(payload.get('sentiment_risk_mode') or 'normal'))}</p>"
        f"<p><strong>Warnings:</strong> {html.escape('; '.join(payload.get('warnings') or []) or 'none')}</p>"
        f"<p><strong>Errors:</strong> {html.escape('; '.join(payload.get('errors') or []) or 'none')}</p>"
        "<h2>Expanded Flags</h2><table><thead><tr><th>Flag</th><th>Value</th></tr></thead>"
        f"<tbody>{flag_rows}</tbody></table>"
        "</main></body></html>"
    )


def render_profile_quality_html(payload: dict[str, Any]) -> str:
    return brand_text(
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>{PRODUCT_BRAND} Smart Profile Quality</title><link rel='icon' href='{favicon_data_uri()}'>"
        "<style>body{font-family:Arial,sans-serif;margin:28px;color:#111827}</style></head><body>"
        f"<h1>{PRODUCT_BRAND} Smart Profile Quality</h1>"
        f"<p>Status: <strong>{html.escape(str(payload.get('status')))}</strong></p>"
        f"<p>Selection mode: <strong>{html.escape(str(payload.get('selection_mode') or 'not set'))}</strong>; "
        f"live-first enabled: {html.escape(str(payload.get('live_first_enabled')))}; "
        f"strict live source: {html.escape(str(payload.get('require_live_selection_sources')))}</p>"
        f"<p>Errors: {html.escape('; '.join(payload.get('errors') or []) or 'none')}</p>"
        f"<p>Warnings: {html.escape('; '.join(payload.get('warnings') or []) or 'none')}</p>"
        "</body></html>"
    )


def print_profile_plan(resolution: SmartProfileResolution) -> None:
    profile = resolution.profile
    flags = resolution.expanded_flags
    print(f"{PRODUCT_BRAND} Smart Profile: {profile.profile_name}")
    print("")
    print(f"Execution mode: {profile.execution_mode}")
    print(f"Broker: {_broker_text(profile.broker_environment)}")
    print(f"Universe: {profile.universe_mode}")
    if flags.get("selection_mode"):
        print(f"Selection mode: {flags.get('selection_mode')}")
    print(f"Market sentiment: {'enabled' if flags.get('market_sentiment', True) else 'disabled'}")
    print(f"Sector sentiment: {'enabled' if flags.get('sector_sentiment', True) else 'disabled'}")
    if flags.get("sentiment_risk_mode"):
        print(f"Sentiment risk mode: {flags.get('sentiment_risk_mode')}")
    if flags.get("production_preview_only"):
        print(f"Target: {flags.get('production_preview_max_previews', 1)} production preview")
    elif flags.get("sandbox_paper_max_orders"):
        print(f"Target: {flags.get('sandbox_paper_max_orders')} sandbox-eligible orders")
    if flags.get("prod_preview_quantity"):
        print(f"Quantity: {flags.get('prod_preview_quantity')} shares per ticker")
    elif flags.get("sandbox_paper_quantity"):
        print(f"Quantity: {flags.get('sandbox_paper_quantity')} shares per ticker")
    if profile.order_defaults:
        print(f"Order type: {profile.order_defaults.get('order_type', 'LIMIT')}")
    print(f"News gate: {'required' if flags.get('require_news_for_sandbox') or flags.get('news_catalyst_check') else 'not required'}")
    print("Quote revalidation: required" if profile.safety_requirements.get("final_quote_revalidation_required") else "Quote revalidation: configured")
    if flags.get("send_sandbox_order_email"):
        print("Email: sandbox order summary")
    elif flags.get("send_production_preview_email"):
        print("Email: production preview summary")
    else:
        print("Email: normal research/digest")
    print(f"Attachments: {'disabled' if flags.get('no_report_attachments') else 'configured'}")
    print("")
    print("Safety:")
    if profile.safety_requirements.get("production_preview_only"):
        print("Production endpoint: preview only")
    else:
        print(f"Production endpoint: {'blocked' if profile.safety_requirements.get('production_endpoint_blocked') else 'profile-controlled'}")
    print(f"Live orders: {'blocked' if profile.safety_requirements.get('live_order_place_blocked') or profile.locked else 'not enabled'}")
    print(f"Market orders: {'blocked' if profile.safety_requirements.get('market_orders_blocked') else 'not used'}")
    print(f"Options: {'blocked' if profile.safety_requirements.get('options_blocked') else 'not used'}")
    print(f"Short selling: {'blocked' if profile.safety_requirements.get('short_selling_blocked') else 'not used'}")
    if profile.confirmation_requirements:
        present = [name for name in profile.confirmation_requirements if bool(getattr_from_flags_or_false(flags, name))]
        print(f"Confirmations required: {', '.join(profile.confirmation_requirements)}")
    for warning in resolution.warnings:
        print(f"Warning: {warning}")
    for error in resolution.errors:
        print(f"Error: {error}")


def getattr_from_flags_or_false(flags: dict[str, Any], name: str) -> bool:
    return bool(flags.get(name))


def _broker_text(value: str) -> str:
    return {
        "none": "none",
        "sandbox": "E*TRADE sandbox",
        "production_preview_only": "E*TRADE production preview only",
        "production_live_locked": "E*TRADE production live locked",
    }.get(value, value)
