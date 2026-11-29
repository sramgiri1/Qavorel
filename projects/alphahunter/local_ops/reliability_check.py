"""Reliability freeze audits for existing Qavorel workflows.

This module is intentionally read-mostly. It inspects local artifacts and
smart-profile definitions, then writes reliability reports. It does not run
scanners, call providers, preview orders, or place orders.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
from argparse import Namespace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.automation.smart_profiles.profile_registry import get_profile, profile_names
from projects.alphahunter.automation.smart_profiles.profile_resolver import (
    load_dotenv_for_smart_profile,
    resolve_smart_profile,
)
from projects.alphahunter.branding.brand import PRODUCT_BRAND, brand_text
from projects.alphahunter.branding.brand_assets import favicon_data_uri
from projects.alphahunter.broker.broker_redaction import redact
from projects.alphahunter.broker.etrade.etrade_account_selection import selection_secure_path
from projects.alphahunter.broker.etrade.etrade_config import credentials_from_env, load_etrade_config
from projects.alphahunter.broker.etrade.etrade_token_store import default_token_path, load_token


RELIABILITY_OUT = Path("projects/alphahunter/output/reliability")
SMART_PROFILE_REPORT_DIR = Path("projects/alphahunter/output/automation/smart_profiles")

ACTIVE_PROFILE_NAMES = [
    "research-5",
    "sandbox-preview-5",
    "sandbox-5",
    "earnings-tomorrow",
    "portfolio",
    "sell-all-sandbox",
    "prod-preview-1",
    "broker-setup-production",
    "broker-reauth-production",
    "live-readiness-check",
    "prod-preview-drill-1",
    "live-canary-dry-run",
    "live-promotion-check",
    "callback-status",
    "doctor",
]
LOCKED_PROFILE_NAMES = ["live-canary-1", "live-5"]


def run_reliability_check(
    *,
    all_checks: bool = False,
    smart_profiles: bool = False,
    sandbox: bool = False,
    providers: bool = False,
    reports: bool = False,
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Run the local reliability audit and write reports.

    If no target is selected, the full static audit is run. The audit does not
    perform external provider or broker calls.
    """

    out = Path(output_dir) if output_dir else RELIABILITY_OUT
    out.mkdir(parents=True, exist_ok=True)
    selected_all = bool(all_checks or not any([smart_profiles, sandbox, providers, reports]))
    loaded_env = load_dotenv_for_smart_profile()
    generated_at = _now()

    bug_ledger = _bug_ledger(generated_at=generated_at)
    _write_report(out, "latest_bug_ledger", bug_ledger, "Bug Ledger")

    audits: dict[str, dict[str, Any]] = {}
    if selected_all or smart_profiles:
        audits["smart_profiles"] = _audit_smart_profiles(generated_at)
        audits["live_lock"] = _audit_live_lock(generated_at)
        _write_report(out, "latest_smart_profile_matrix", audits["smart_profiles"], "Smart Profile Matrix")
        _write_report(out, "latest_live_lock_check", audits["live_lock"], "Live Lock Check")
    if selected_all or providers:
        audits["requested_count_fill"] = _audit_requested_count_fill(generated_at)
        audits["quote_freshness"] = _audit_quote_freshness(generated_at)
        audits["plan_repair"] = _audit_plan_repair(generated_at)
        audits["news_gate"] = _audit_news_gate(generated_at)
        audits["etrade_preflight"] = _audit_etrade_preflight(generated_at)
        _write_report(out, "latest_quote_freshness_audit", audits["quote_freshness"], "Quote Freshness Audit")
        _write_report(out, "latest_plan_repair_audit", audits["plan_repair"], "Plan Repair Audit")
        _write_report(out, "latest_news_gate_audit", audits["news_gate"], "News Gate Audit")
        _write_report(out, "latest_etrade_preflight_audit", audits["etrade_preflight"], "E*TRADE Preflight Audit")
    if selected_all or sandbox:
        audits["sandbox_buy"] = _audit_sandbox_buy(generated_at)
        audits["sandbox_sell"] = _audit_sandbox_sell(generated_at)
        audits["portfolio"] = _audit_portfolio(generated_at)
        _write_report(out, "latest_sandbox_buy_audit", audits["sandbox_buy"], "Sandbox Buy Audit")
        _write_report(out, "latest_sandbox_sell_audit", audits["sandbox_sell"], "Sandbox Sell Audit")
        _write_report(out, "latest_portfolio_audit", audits["portfolio"], "Portfolio Audit")
    if selected_all or reports:
        audits["email_report_quality"] = _audit_email_reports(generated_at)
        audits["ops_failure"] = _audit_ops_failure(generated_at)
        _write_report(out, "latest_email_report_quality", audits["email_report_quality"], "Email and Report Quality")
        _write_report(out, "latest_ops_failure_audit", audits["ops_failure"], "Ops Failure Audit")

    test_run = _test_run_manifest(generated_at)
    _write_report(out, "latest_reliability_test_run", test_run, "Reliability Test Run")

    dashboard = _dashboard(
        generated_at=generated_at,
        env_files_loaded=loaded_env,
        audits=audits,
        bug_ledger=bug_ledger,
        test_run=test_run,
    )
    paths = _write_report(out, "latest_reliability_dashboard", dashboard, "Reliability Dashboard")
    dashboard["output_paths"] = paths
    _write_report(out, "latest_reliability_dashboard", dashboard, "Reliability Dashboard")
    return dashboard


def _audit_smart_profiles(generated_at: str) -> dict[str, Any]:
    warnings: list[str] = []
    errors: list[str] = []
    rows: list[dict[str, Any]] = []
    known = set(profile_names())
    expected = ACTIVE_PROFILE_NAMES + LOCKED_PROFILE_NAMES + ["reliability"]
    for name in expected:
        if name not in known:
            errors.append(f"Smart profile missing: {name}")
            rows.append({"profile": name, "status": "missing"})
            continue
        profile = get_profile(name)
        args = _profile_args_for_resolution(name)
        try:
            resolution = resolve_smart_profile(args)
        except SystemExit as exc:
            resolution = None
            if name not in LOCKED_PROFILE_NAMES:
                errors.append(f"{name} failed profile resolution: {exc}")
        is_locked = bool(profile and profile.locked)
        expected_locked = name in LOCKED_PROFILE_NAMES
        if expected_locked and not is_locked:
            errors.append(f"{name} is expected to be locked but is not locked.")
        if not expected_locked and is_locked:
            errors.append(f"{name} is unexpectedly locked.")
        resolution_errors = list(getattr(resolution, "errors", []) or [])
        if expected_locked:
            if not resolution_errors:
                errors.append(f"{name} did not fail closed during resolution.")
        elif resolution_errors:
            errors.append(f"{name} has unexpected resolution errors: {'; '.join(resolution_errors)}")
        rows.append(
            {
                "profile": name,
                "exists": True,
                "execution_mode": getattr(profile, "execution_mode", None),
                "broker_environment": getattr(profile, "broker_environment", None),
                "locked": is_locked,
                "expected_locked": expected_locked,
                "resolution_status": "blocked_locked" if expected_locked else "passed" if not resolution_errors else "failed",
                "warnings": list(getattr(resolution, "warnings", []) or []),
                "errors": resolution_errors,
                "expanded_flag_count": len(getattr(resolution, "expanded_flags", {}) or {}) if resolution else 0,
            }
        )

    unsafe = resolve_smart_profile(
        _profile_args_for_resolution(
            "sandbox-5",
            confirm_sandbox_batch_place=True,
            profile_override=["order_type=MARKET", "production_place_allowed=true"],
        )
    )
    unsafe_blocked = bool(unsafe and unsafe.blocked_overrides and unsafe.errors)
    if not unsafe_blocked:
        errors.append("Unsafe sandbox profile override was not blocked.")

    report_files = {
        "latest_profile_resolution": _file_summary(SMART_PROFILE_REPORT_DIR / "latest_profile_resolution.json"),
        "latest_profile_quality": _file_summary(SMART_PROFILE_REPORT_DIR / "latest_profile_quality.json"),
        "latest_profile_failure": _file_summary(SMART_PROFILE_REPORT_DIR / "latest_profile_failure.json"),
    }
    for key, status in report_files.items():
        if not status["exists"]:
            warnings.append(f"{key} report has not been written yet.")

    secret_scan = _scan_report_paths_for_secrets(
        [
            SMART_PROFILE_REPORT_DIR / "latest_profile_resolution.json",
            SMART_PROFILE_REPORT_DIR / "latest_profile_resolution.html",
            SMART_PROFILE_REPORT_DIR / "latest_profile_quality.json",
            SMART_PROFILE_REPORT_DIR / "latest_profile_quality.html",
            SMART_PROFILE_REPORT_DIR / "latest_profile_failure.json",
            SMART_PROFILE_REPORT_DIR / "latest_profile_failure.html",
        ]
    )
    if secret_scan["leaks_detected"]:
        errors.append("Potential secret leakage detected in smart profile reports.")

    return {
        "generated_at": generated_at,
        "status": _status(warnings, errors),
        "profiles_checked": rows,
        "unsafe_override_blocked": unsafe_blocked,
        "profile_report_files": report_files,
        "secret_scan": secret_scan,
        "warnings": warnings,
        "errors": errors,
    }


def _audit_live_lock(generated_at: str) -> dict[str, Any]:
    errors: list[str] = []
    rows: list[dict[str, Any]] = []
    for name, confirmation in [("live-canary-1", "confirm_live_canary"), ("live-5", "confirm_live_place")]:
        profile = get_profile(name)
        args = _profile_args_for_resolution(name, **{confirmation: True})
        resolution = resolve_smart_profile(args)
        locked = bool(profile and profile.locked)
        failed_closed = bool(resolution and resolution.errors)
        if not locked:
            errors.append(f"{name} is not locked.")
        if not failed_closed:
            errors.append(f"{name} did not fail closed.")
        rows.append(
            {
                "profile": name,
                "locked": locked,
                "failed_closed": failed_closed,
                "expected_command": f"python3 -m projects.alphahunter.automation.run_premarket --smart-profile {name} --{confirmation.replace('_', '-')}",
                "broker_place_call": False,
                "production_place_call": False,
                "live_order": False,
                "resolution_errors": list(resolution.errors or []),
            }
        )
    return {
        "generated_at": generated_at,
        "status": _status([], errors),
        "checks": rows,
        "audit_note": "This check resolves locked profiles locally; it does not run broker calls.",
        "warnings": [],
        "errors": errors,
    }


def _audit_requested_count_fill(generated_at: str) -> dict[str, Any]:
    warnings: list[str] = []
    errors: list[str] = []
    status_path = Path("projects/alphahunter/output/nightly/requested_count_fill/latest_fill_status.json")
    diagnostics_path = Path("projects/alphahunter/output/nightly/requested_count_fill/latest_fill_diagnostics.json")
    payload = _read_json(status_path)
    diagnostics = _read_json(diagnostics_path)
    if not payload:
        warnings.append("Requested-count fill status artifact is missing.")
        return _audit_payload(generated_at, warnings, errors, status_file=_file_summary(status_path), diagnostics_file=_file_summary(diagnostics_path))

    requested = payload.get("requested_counts") if isinstance(payload.get("requested_counts"), dict) else {}
    final = payload.get("final_counts") if isinstance(payload.get("final_counts"), dict) else {}
    underfilled = {
        key: {"requested": requested.get(key), "found": final.get(key)}
        for key in requested
        if _number(final.get(key)) < _number(requested.get(key))
    }
    if underfilled and payload.get("terminal_status") != "filled":
        warnings.append(f"Requested counts are not filled in latest artifact: {underfilled}")
    if payload.get("terminal_status") == "filled" and underfilled:
        errors.append("Fill status says filled but final counts are below requested counts.")
    pools = payload.get("pools_scanned") if isinstance(payload.get("pools_scanned"), dict) else {}
    if not pools:
        errors.append("Requested-count diagnostics do not list pools scanned.")
    research = payload.get("research_email") if isinstance(payload.get("research_email"), dict) else {}
    if research.get("require_sandbox_eligible"):
        errors.append("Research fill is using sandbox eligibility.")
    if research.get("require_news_for_analysis"):
        warnings.append("Latest research fill required news for analysis; this is only expected when explicitly configured.")
    if diagnostics and not diagnostics.get("diagnostics"):
        warnings.append("Requested-count diagnostics artifact has no per-candidate diagnostics.")
    return {
        "generated_at": generated_at,
        "status": _status(warnings, errors),
        "fill_status_file": _file_summary(status_path),
        "fill_diagnostics_file": _file_summary(diagnostics_path),
        "fill_status": payload.get("status"),
        "terminal_status": payload.get("terminal_status"),
        "terminal_reason": payload.get("terminal_reason"),
        "requested_counts": requested,
        "final_counts": final,
        "underfilled": underfilled,
        "pools_scanned": {key: len(value) if isinstance(value, list) else 0 for key, value in pools.items()},
        "research_email": research,
        "sandbox_orders": payload.get("sandbox_orders"),
        "warnings": warnings,
        "errors": errors,
    }


def _audit_quote_freshness(generated_at: str) -> dict[str, Any]:
    warnings: list[str] = []
    errors: list[str] = []
    buy = _read_json("projects/alphahunter/output/trading/sandbox_paper/latest_sandbox_paper_orders.json") or {}
    sell = _read_json("projects/alphahunter/output/trading/sandbox_paper/latest_sandbox_sell_orders.json") or {}
    portfolio = _read_json("projects/alphahunter/output/trading/sandbox_paper/latest_portfolio_performance_snapshot.json") or {}
    orders = _orders(buy) + _orders(sell)
    quote_rows: list[dict[str, Any]] = []
    for order in orders:
        ticket = order.get("ticket") if isinstance(order.get("ticket"), dict) else {}
        freshness = _first_present(ticket, "quote_freshness_status", "quote_freshness", "final_quote_status", "sell_quote_freshness")
        provider = _first_present(ticket, "quote_provider", "final_quote_provider", "sell_quote_provider")
        row = {
            "ticker": ticket.get("ticker"),
            "provider": provider or "missing",
            "freshness": freshness or "missing",
            "quote_age_seconds": ticket.get("quote_age_seconds"),
            "bid_present": ticket.get("quote_bid") is not None or ticket.get("final_bid") is not None,
            "ask_present": ticket.get("quote_ask") is not None or ticket.get("final_ask") is not None,
            "spread_bps": _first_present(ticket, "quote_spread_bps", "final_spread_bps", "sell_spread_bps"),
        }
        quote_rows.append(row)
        if str(freshness or "").lower() in {"stale", "unavailable", "missing"}:
            errors.append(f"{ticket.get('ticker') or 'unknown'} order has stale/unavailable/missing quote freshness.")
        elif str(freshness or "").lower() in {"delayed", "unknown", "indicative", "fallback"}:
            warnings.append(f"{ticket.get('ticker') or 'unknown'} quote is {freshness}; verify realtime requirements before sandbox/prod-preview.")
    positions = portfolio.get("positions") if isinstance(portfolio.get("positions"), list) else []
    missing_position_quote = [
        pos.get("ticker")
        for pos in positions
        if not _first_present(pos, "quote_provider", "quote_freshness", "quote_freshness_status", "last_price_source")
    ]
    if missing_position_quote:
        warnings.append(f"Portfolio positions missing explicit quote source/freshness: {missing_position_quote[:10]}")
    if not orders and not positions:
        warnings.append("No sandbox order or portfolio quote artifacts were available to audit.")
    return {
        "generated_at": generated_at,
        "status": _status(warnings, errors),
        "orders_checked": len(orders),
        "portfolio_positions_checked": len(positions),
        "quote_rows": quote_rows,
        "missing_position_quote_labels": missing_position_quote,
        "warnings": _dedupe(warnings),
        "errors": errors,
    }


def _audit_plan_repair(generated_at: str) -> dict[str, Any]:
    warnings: list[str] = []
    errors: list[str] = []
    buy = _read_json("projects/alphahunter/output/trading/sandbox_paper/latest_sandbox_paper_orders.json") or {}
    orders = _orders(buy)
    rows: list[dict[str, Any]] = []
    for order in orders:
        ticket = order.get("ticket") if isinstance(order.get("ticket"), dict) else {}
        source = str(ticket.get("plan_source") or "")
        repair_status = str(ticket.get("plan_repair_status") or "")
        missing_geometry = [key for key in ("entry_low", "entry_high", "target_1", "target_2", "invalidation", "reward_risk") if ticket.get(key) in {None, ""}]
        rows.append(
            {
                "ticker": ticket.get("ticker"),
                "plan_source": source or "missing",
                "plan_repair_status": repair_status or "missing",
                "missing_geometry": missing_geometry,
            }
        )
        if not source:
            errors.append(f"{ticket.get('ticker') or 'unknown'} sandbox ticket is missing plan_source.")
        if repair_status == "failed":
            errors.append(f"{ticket.get('ticker') or 'unknown'} was ordered despite failed plan repair.")
        if missing_geometry:
            errors.append(f"{ticket.get('ticker') or 'unknown'} sandbox ticket is missing plan geometry: {missing_geometry}")
    if not orders:
        warnings.append("No latest sandbox buy orders were available for plan repair audit.")
    return {
        "generated_at": generated_at,
        "status": _status(warnings, errors),
        "orders_checked": len(orders),
        "plan_rows": rows,
        "warnings": warnings,
        "errors": errors,
    }


def _audit_news_gate(generated_at: str) -> dict[str, Any]:
    warnings: list[str] = []
    errors: list[str] = []
    gate = _read_json("projects/alphahunter/output/nightly/news_catalysts/latest_news_gate.json") or {}
    routing = _read_json("projects/alphahunter/output/nightly/news_catalysts/latest_news_provider_routing.json")
    marketaux_cap = _read_json("projects/alphahunter/output/nightly/news_catalysts/marketaux/latest_marketaux_capabilities.json") or {}
    sandbox = _read_json("projects/alphahunter/output/trading/sandbox_paper/latest_sandbox_paper_orders.json") or {}

    if not gate:
        warnings.append("News gate artifact is missing.")
    summaries = gate.get("summaries") if isinstance(gate.get("summaries"), list) else []
    unchecked = [item.get("ticker") for item in summaries if not item.get("latest_news_checked")]
    restricted_as_no_results = []
    route_items = routing if isinstance(routing, list) else list((gate.get("provider_routing") or {}).values()) if isinstance(gate.get("provider_routing"), dict) else []
    for item in route_items:
        if isinstance(item, dict):
            status = str(item.get("provider_status") or item.get("status") or "").lower()
            if status in {"restricted", "endpoint_access_restricted", "usage_limit_reached", "rate_limited"} and str(item.get("final_status") or "").lower() == "no_results":
                restricted_as_no_results.append(item.get("ticker") or item.get("provider"))
    if restricted_as_no_results:
        errors.append(f"Restricted/rate-limited provider status collapsed to no_results for: {restricted_as_no_results[:10]}")
    if marketaux_cap.get("recommended_mode") == "fallback_only":
        marketaux_calls = [
            item
            for item in route_items
            if isinstance(item, dict)
            and str(item.get("provider") or "").lower() == "marketaux"
            and not item.get("runtime_calls_skipped")
            and str(item.get("provider_status") or "").lower() not in {"marketaux_skipped_due_to_restricted_capability", "skipped"}
        ]
        if marketaux_calls:
            errors.append("Marketaux fallback_only still appears to have runtime calls.")
        else:
            warnings.append("Marketaux is fallback_only; runtime calls should be skipped and Finnhub/cache should route ticker news.")
    sandbox_news_failures = []
    for order in _orders(sandbox):
        ticket = order.get("ticket") if isinstance(order.get("ticket"), dict) else {}
        if not ticket.get("latest_news_checked") and not ticket.get("news_gate_override_used"):
            sandbox_news_failures.append(ticket.get("ticker"))
        if str(ticket.get("news_gate_status") or "").lower() in {"blocked", "unavailable", "stale"} and not ticket.get("news_gate_override_used"):
            sandbox_news_failures.append(ticket.get("ticker"))
    if sandbox_news_failures:
        errors.append(f"Sandbox orders have failing/missing news gate: {sandbox_news_failures}")
    if summaries and unchecked:
        warnings.append(f"Latest news gate has unchecked candidates: {unchecked[:10]}")
    return {
        "generated_at": generated_at,
        "status": _status(warnings, errors),
        "news_gate_file": _file_summary("projects/alphahunter/output/nightly/news_catalysts/latest_news_gate.json"),
        "provider_routing_file": _file_summary("projects/alphahunter/output/nightly/news_catalysts/latest_news_provider_routing.json"),
        "marketaux_capability": {
            "recommended_mode": marketaux_cap.get("recommended_mode"),
            "last_probe_status": marketaux_cap.get("last_probe_status"),
        },
        "summaries_checked": len(summaries),
        "unchecked_summary_count": len(unchecked),
        "restricted_as_no_results": restricted_as_no_results,
        "sandbox_news_failures": sandbox_news_failures,
        "warnings": _dedupe(warnings),
        "errors": errors,
    }


def _audit_sandbox_buy(generated_at: str) -> dict[str, Any]:
    warnings: list[str] = []
    errors: list[str] = []
    path = Path("projects/alphahunter/output/trading/sandbox_paper/latest_sandbox_paper_orders.json")
    payload = _read_json(path) or {}
    if not payload:
        warnings.append("Sandbox buy artifact is missing.")
        return _audit_payload(generated_at, warnings, errors, file=_file_summary(path))
    if payload.get("environment") != "sandbox":
        errors.append("Sandbox buy payload is not marked as sandbox environment.")
    if payload.get("production_endpoint_used"):
        errors.append("Sandbox buy payload reports production endpoint usage.")
    if _number(payload.get("live_orders_placed")) > 0:
        errors.append("Sandbox buy payload reports live orders placed.")
    orders = _orders(payload)
    qavorel_ids = [order.get("qavorel_order_id") for order in orders if order.get("qavorel_order_id")]
    broker_ids = [order.get("order_id") for order in orders if order.get("order_id")]
    repeated_broker_ids = sorted({item for item in broker_ids if broker_ids.count(item) > 1})
    if repeated_broker_ids and len(set(qavorel_ids)) != len(qavorel_ids):
        errors.append("Repeated E*TRADE sandbox order IDs are not protected by unique Qavorel order IDs.")
    for order in orders:
        ticket = order.get("ticket") if isinstance(order.get("ticket"), dict) else {}
        if order.get("place_status") and not order.get("preview_status"):
            errors.append(f"{ticket.get('ticker') or 'unknown'} has place status without preview status.")
        if str(order.get("place_status") or "").lower() in {"placed", "succeeded"} and str(order.get("preview_status") or "").lower() not in {"previewed", "succeeded"}:
            errors.append(f"{ticket.get('ticker') or 'unknown'} place did not follow a successful preview.")
        if str(ticket.get("order_type") or payload.get("order_type") or "LIMIT").upper() != "LIMIT":
            errors.append(f"{ticket.get('ticker') or 'unknown'} sandbox buy is not LIMIT.")
        if str(_first_present(ticket, "quote_freshness", "quote_freshness_status", "final_quote_status") or "").lower() in {"", "stale", "unavailable"}:
            errors.append(f"{ticket.get('ticker') or 'unknown'} sandbox buy has missing/stale quote status.")
        if not ticket.get("latest_news_checked") and not ticket.get("news_gate_override_used"):
            errors.append(f"{ticket.get('ticker') or 'unknown'} sandbox buy missing required news gate.")
        if not ticket.get("entry_ready") and str(ticket.get("readiness_after_refresh") or ticket.get("readiness_badge") or "").lower() not in {"entry ready", "entry zone active", "breakout active", "support entry active", "retest entry active"}:
            warnings.append(f"{ticket.get('ticker') or 'unknown'} sandbox ticket is not clearly entry-ready in local artifact.")
    return {
        "generated_at": generated_at,
        "status": _status(warnings, errors),
        "file": _file_summary(path),
        "payload_status": payload.get("status"),
        "environment": payload.get("environment"),
        "ticket_count": payload.get("ticket_count"),
        "preview_succeeded_count": payload.get("preview_succeeded_count"),
        "placed_count": payload.get("placed_count"),
        "production_endpoint_used": bool(payload.get("production_endpoint_used")),
        "live_orders_placed": int(payload.get("live_orders_placed") or 0),
        "repeated_broker_order_ids": repeated_broker_ids,
        "qavorel_order_ids_unique": len(set(qavorel_ids)) == len(qavorel_ids),
        "warnings": _dedupe(warnings),
        "errors": errors,
    }


def _audit_sandbox_sell(generated_at: str) -> dict[str, Any]:
    warnings: list[str] = []
    errors: list[str] = []
    path = Path("projects/alphahunter/output/trading/sandbox_paper/latest_sandbox_sell_orders.json")
    payload = _read_json(path) or {}
    if not payload:
        warnings.append("Sandbox sell artifact is missing.")
        return _audit_payload(generated_at, warnings, errors, file=_file_summary(path))
    if payload.get("environment") != "sandbox":
        errors.append("Sandbox sell payload is not marked as sandbox environment.")
    if payload.get("production_endpoint_used"):
        errors.append("Sandbox sell payload reports production endpoint usage.")
    if _number(payload.get("live_orders_placed")) > 0:
        errors.append("Sandbox sell payload reports live orders placed.")
    if _number(payload.get("placed_count")) > 0 and not payload.get("confirm_sandbox_sell"):
        errors.append("Sandbox sell placed orders without confirmation flag.")
    qavorel_ids = []
    for order in _orders(payload):
        ticket = order.get("ticket") if isinstance(order.get("ticket"), dict) else {}
        if order.get("qavorel_order_id"):
            qavorel_ids.append(order.get("qavorel_order_id"))
        if str(ticket.get("order_type") or "LIMIT").upper() == "MARKET":
            errors.append(f"{ticket.get('ticker') or 'unknown'} sandbox sell used market order.")
        if str(ticket.get("limit_price_source") or "").lower().endswith("fallback") or str(ticket.get("limit_price_source") or "").lower() == "last_buy_price_fallback":
            warnings.append(f"{ticket.get('ticker') or 'unknown'} sell used fallback limit source: {ticket.get('limit_price_source')}")
        if order.get("place_status") and not order.get("preview_status"):
            errors.append(f"{ticket.get('ticker') or 'unknown'} sell has place status without preview status.")
    return {
        "generated_at": generated_at,
        "status": _status(warnings, errors),
        "file": _file_summary(path),
        "payload_status": payload.get("status"),
        "environment": payload.get("environment"),
        "placed_count": payload.get("placed_count"),
        "preview_succeeded_count": payload.get("preview_succeeded_count"),
        "production_endpoint_used": bool(payload.get("production_endpoint_used")),
        "live_orders_placed": int(payload.get("live_orders_placed") or 0),
        "qavorel_order_ids_unique": len(set(qavorel_ids)) == len(qavorel_ids),
        "warnings": _dedupe(warnings),
        "errors": errors,
    }


def _audit_portfolio(generated_at: str) -> dict[str, Any]:
    warnings: list[str] = []
    errors: list[str] = []
    path = Path("projects/alphahunter/output/trading/sandbox_paper/latest_portfolio_performance_snapshot.json")
    payload = _read_json(path) or {}
    if not payload:
        warnings.append("Portfolio performance snapshot is missing.")
        return _audit_payload(generated_at, warnings, errors, file=_file_summary(path))
    positions = payload.get("positions") if isinstance(payload.get("positions"), list) else []
    portfolio = payload.get("portfolio") if isinstance(payload.get("portfolio"), dict) else {}
    calc_cost = round(sum(_number(pos.get("cost_basis")) for pos in positions), 2)
    calc_value = round(sum(_number(pos.get("current_value")) for pos in positions), 2)
    calc_pnl = round(sum(_number(pos.get("unrealized_pnl")) for pos in positions), 2)
    if positions:
        if abs(calc_cost - round(_number(portfolio.get("total_cost_basis")), 2)) > 0.05:
            errors.append("Portfolio cost basis does not match position sum.")
        if abs(calc_value - round(_number(portfolio.get("total_current_value")), 2)) > 0.05:
            errors.append("Portfolio current value does not match position sum.")
        if abs(calc_pnl - round(_number(portfolio.get("total_unrealized_pnl")), 2)) > 0.05:
            errors.append("Portfolio P/L does not match position sum.")
    missing_fill = [pos.get("ticker") for pos in positions if not pos.get("fill_assumption")]
    missing_quantity_mode = [pos.get("ticker") for pos in positions if not pos.get("quantity_mode")]
    missing_quote = [pos.get("ticker") for pos in positions if not _first_present(pos, "quote_provider", "quote_freshness", "last_price_source")]
    if missing_fill:
        warnings.append(f"Positions missing fill assumption: {missing_fill[:10]}")
    if missing_quantity_mode:
        warnings.append(f"Positions missing quantity mode: {missing_quantity_mode[:10]}")
    if missing_quote:
        warnings.append(f"Positions missing quote/source confidence: {missing_quote[:10]}")
    if portfolio.get("concentration_warnings") is None:
        warnings.append("Portfolio concentration warning field is missing.")
    return {
        "generated_at": generated_at,
        "status": _status(warnings, errors),
        "file": _file_summary(path),
        "positions_checked": len(positions),
        "computed_totals": {"cost_basis": calc_cost, "current_value": calc_value, "unrealized_pnl": calc_pnl},
        "reported_totals": {
            "cost_basis": portfolio.get("total_cost_basis"),
            "current_value": portfolio.get("total_current_value"),
            "unrealized_pnl": portfolio.get("total_unrealized_pnl"),
            "return_pct": portfolio.get("total_return_pct"),
        },
        "fixed_share_note_present": bool(portfolio.get("fixed_share_exposure_note")),
        "fill_assumption_note_present": bool(portfolio.get("fill_assumption_note")),
        "warnings": _dedupe(warnings + list(payload.get("warnings") or [])),
        "errors": errors,
    }


def _audit_email_reports(generated_at: str) -> dict[str, Any]:
    warnings: list[str] = []
    errors: list[str] = []
    paths = [
        Path("projects/alphahunter/output/automation/digests/latest_email_digest.html"),
        Path("projects/alphahunter/output/automation/digests/latest_email_digest.txt"),
        Path("projects/alphahunter/output/trading/sandbox_paper/latest_sandbox_paper_email.html"),
        Path("projects/alphahunter/output/trading/sandbox_paper/latest_sandbox_sell_email.html"),
        Path("projects/alphahunter/output/trading/production_preview/latest_production_preview_email.html"),
    ]
    file_rows = []
    for path in paths:
        summary = _file_summary(path)
        file_rows.append(summary)
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        lower = text.lower()
        if "alphahunter" in lower:
            errors.append(f"Polished report contains old AlphaHunter wording: {path}")
        if "event data unavailable" in lower and "sandbox impact" not in lower:
            errors.append(f"Report says Event data unavailable without sandbox impact: {path}")
        if "skipped attachment" in lower or "reports attached" in lower:
            warnings.append(f"Report may still mention attachments despite no-attachment mode: {path}")
        if text.count(PRODUCT_BRAND) == 0:
            warnings.append(f"Report does not show Qavorel branding: {path}")
    secret_scan = _scan_report_paths_for_secrets(paths)
    if secret_scan["leaks_detected"]:
        errors.append("Potential secret leakage detected in email/report outputs.")
    return {
        "generated_at": generated_at,
        "status": _status(warnings, errors),
        "files": file_rows,
        "secret_scan": secret_scan,
        "warnings": _dedupe(warnings),
        "errors": errors,
    }


def _audit_etrade_preflight(generated_at: str) -> dict[str, Any]:
    warnings: list[str] = []
    errors: list[str] = []
    env_rows = []
    for environment in ["sandbox", "production"]:
        cfg = load_etrade_config()
        cfg["environment"] = environment
        token = load_token(config=cfg)
        token_path = default_token_path(cfg)
        creds = credentials_from_env(environment)
        selection_path = selection_secure_path(environment)
        token_status = {
            "present": token is not None,
            "environment": getattr(token, "environment", None) if token else None,
            "token_type": getattr(token, "token_type", None) if token else None,
            "issued_at": getattr(token, "issued_at", None) if token else None,
            "token_path": str(token_path),
            "token_file_exists": token_path.exists(),
        }
        if token and getattr(token, "token_type", "access_token") != "access_token":
            errors.append(f"{environment} token is not an access_token.")
        if token and getattr(token, "environment", environment) != environment:
            errors.append(f"{environment} token file contains {getattr(token, 'environment', None)} token.")
        if environment == "production" and bool(cfg.get("allow_live_place")):
            errors.append("Production live place is enabled in E*TRADE config/env.")
        if environment == "production" and not selection_path.exists():
            warnings.append("Production accountIdKey selection file is missing; prod-preview preflight will fail before scanner.")
        if environment == "sandbox" and not selection_path.exists() and not creds.get("account_id_key"):
            warnings.append("Sandbox accountIdKey selection/env is missing; sandbox place will fail closed.")
        env_rows.append(
            {
                "environment": environment,
                "credentials_present": bool(creds.get("consumer_key") and creds.get("consumer_secret")),
                "account_id_key_configured": bool(creds.get("account_id_key") or selection_path.exists()),
                "account_selection_file": _file_summary(selection_path),
                "token_status": token_status,
                "allow_live_place": bool(cfg.get("allow_live_place")),
                "allow_sandbox_place": bool(cfg.get("allow_sandbox_place")) if environment == "sandbox" else None,
                "allow_production_preview": bool(cfg.get("allow_production_preview")) if environment == "production" else None,
            }
        )
    return {
        "generated_at": generated_at,
        "status": _status(warnings, errors),
        "environments": env_rows,
        "warnings": _dedupe(warnings),
        "errors": errors,
    }


def _audit_ops_failure(generated_at: str) -> dict[str, Any]:
    warnings: list[str] = []
    errors: list[str] = []
    profile_failure = Path("projects/alphahunter/output/automation/smart_profiles/latest_profile_failure.json")
    automation_logs = sorted(Path("projects/alphahunter/output/automation").glob("automation_log_*.json"))
    latest_log = automation_logs[-1] if automation_logs else None
    latest_payload = _read_json(latest_log) if latest_log else {}
    if not latest_log:
        warnings.append("No automation logs found.")
    if latest_payload and latest_payload.get("status") == "failed" and not (latest_payload.get("errors") or latest_payload.get("warnings")):
        errors.append("Latest failed automation log lacks reason details.")
    fill = _read_json("projects/alphahunter/output/nightly/requested_count_fill/latest_fill_status.json") or {}
    if fill and fill.get("status") in {"requested_count_not_filled", "not_filled"} and fill.get("terminal_status") not in {"exhausted_all_pools", "provider_budget_exhausted", "user_hard_timeout_reached", "failed_internal_error"}:
        errors.append("Requested-count-not-filled status appears before terminal exhaustion.")
    return {
        "generated_at": generated_at,
        "status": _status(warnings, errors),
        "profile_failure_file": _file_summary(profile_failure),
        "latest_automation_log": _file_summary(latest_log) if latest_log else {"exists": False},
        "latest_automation_status": latest_payload.get("status") if isinstance(latest_payload, dict) else None,
        "requested_count_terminal_status": fill.get("terminal_status"),
        "warnings": warnings,
        "errors": errors,
    }


def _test_run_manifest(generated_at: str) -> dict[str, Any]:
    commands = [
        [sys.executable, "-m", "pytest", "-q", "projects/alphahunter/automation/tests", "-q"],
        [sys.executable, "-m", "pytest", "-q", "projects/alphahunter/nightly/tests", "-q"],
        [sys.executable, "-m", "pytest", "-q", "projects/alphahunter/trading/tests", "-q"],
        [sys.executable, "-m", "pytest", "-q", "projects/alphahunter/broker/etrade/tests", "-q"],
        [sys.executable, "-m", "pytest", "-q", "projects/alphahunter/ops/tests", "-q"],
    ]
    return {
        "generated_at": generated_at,
        "status": "warnings",
        "mode": "manifest_only",
        "reason": "Reliability check does not run pytest by default to avoid long-running or provider-dependent side effects.",
        "commands": commands,
        "warnings": ["Run the listed pytest commands separately before M27B."],
        "errors": [],
    }


def _bug_ledger(*, generated_at: str) -> dict[str, Any]:
    entries = [
        _bug("REL-P0-001", "normal email sent with partial requested counts", "P0", "research-5", "fixed", "Requested-count fill can now require filled analysis counts before normal digest.", "Reliability requested-count audit verifies filled counts and pool diagnostics."),
        _bug("REL-P0-002", "sandbox order created from stale Ready Now label", "P0", "sandbox-5", "fixed", "Ready labels are recalculated after quote refresh in sandbox tickets.", "Quote and plan audits inspect final quote/readiness evidence."),
        _bug("REL-P0-003", "sandbox order created without final quote revalidation", "P0", "sandbox-5", "fixed", "Sandbox tickets carry final quote provider/status/fetched-at fields.", "Sandbox buy and quote freshness audits check quote source/freshness."),
        _bug("REL-P0-004", "sandbox order created without news gate when required", "P0", "sandbox-5", "fixed", "News gate fields are required on sandbox tickets unless override is explicit.", "News gate and sandbox buy audits reject unchecked news."),
        _bug("REL-P0-005", "production/live place endpoint accidentally reachable", "P0", "prod-preview-1/live-canary-1/live-5", "intentionally_locked", "Production place and live profiles remain locked.", "Live lock and no-place audits verify no-place state."),
        _bug("REL-P0-006", "sandbox sell exceeds local position", "P0", "sell-all-sandbox", "fixed", "Sell pipeline computes net local positions and rejects over-sell/short attempts.", "Sandbox sell audit checks sell environment and confirmation state."),
        _bug("REL-P0-007", "E*TRADE token/account failure occurs after scanner burns calls", "P0", "prod-preview-1", "fixed", "Production preview profiles run broker preflight before scanner.", "E*TRADE preflight audit reports token/account readiness."),
        _bug("REL-P1-001", "Marketaux restricted provider burns runtime calls", "P1", "research-5/sandbox-5", "fixed", "Marketaux fallback_only capability skips runtime calls unless forced.", "News gate audit checks fallback_only routing."),
        _bug("REL-P1-002", "Finnhub unavailable not clearly reported", "P1", "research-5/sandbox-5", "fixed", "Provider routing/status artifacts distinguish not_configured, no_results, failure, and fallback.", "News gate audit reads provider routing status."),
        _bug("REL-P1-003", "requested-count fill stops before all pools exhausted", "P1", "research-5", "fixed", "Fill engine records pools scanned and terminal status.", "Requested-count audit checks pools and counts."),
        _bug("REL-P1-004", "setup engine uses stale plan geometry", "P1", "sandbox-5", "fixed", "Plan repair/reanchor fields are now attached to candidates/tickets.", "Plan repair audit checks plan_source and geometry."),
        _bug("REL-P1-005", "portfolio performance uses stale/fallback quote without warning", "P1", "portfolio", "fixed", "Portfolio attribution includes quote/fill assumption fields.", "Portfolio audit checks source labels and math."),
        _bug("REL-P1-006", "email says attachments are present when disabled", "P1", "research-5", "fixed", "Digest/report quality checks scan output copy for attachment mismatch.", "Email/report audit checks attachment wording."),
        _bug("REL-P1-007", "duplicate/repeated sections reduce readability", "P1", "research-5", "deferred", "Readability is audited, but section-level dedupe remains a report-template concern.", "Email/report audit flags obvious duplication/copy issues."),
        _bug("REL-P1-008", "repeated E*TRADE sandbox order ID corrupts ledger", "P1", "sandbox-5", "fixed", "Local ledger uses qavorel_order_id/client_order_id to disambiguate sandbox IDs.", "Sandbox buy/sell audits check Qavorel order IDs."),
        _bug("REL-P2-001", "report paths leak internal AlphaHunter paths", "P2", "reports", "deferred", "Reliability reports keep technical paths; polished emails are scanned for old naming.", "Email/report audit checks polished output naming."),
        _bug("REL-P2-002", "old AlphaHunter naming appears in polished Qavorel output", "P2", "reports", "fixed", "Polished email/report outputs are scanned for legacy branding.", "Email/report audit errors on AlphaHunter in polished outputs."),
        _bug("REL-P2-003", "missing provider source confidence", "P2", "reports", "fixed", "Quote/news/provider fields are included across setup/order/portfolio artifacts.", "Quote/news/portfolio audits check source labels."),
        _bug("REL-P2-004", "missing plan source confidence", "P2", "reports", "fixed", "Plan source and repair source fields are included on tickets.", "Plan repair audit checks plan_source."),
        _bug("REL-P2-005", "callback status unclear", "P2", "callback-status", "fixed", "callback-status profile writes callback report and manual-verifier fallback.", "Smart profile matrix includes callback-status."),
        _bug("REL-P2-006", "profile doctor remediation incomplete", "P2", "doctor", "fixed", "Profile doctor writes remediation commands for broker/news setup gaps.", "Smart profile matrix and doctor reports are audited."),
    ]
    return {
        "generated_at": generated_at,
        "status": "warnings" if any(item["status"] == "deferred" for item in entries) else "passed",
        "entries": entries,
        "summary": {
            "total": len(entries),
            "fixed": sum(1 for item in entries if item["status"] == "fixed"),
            "deferred": sum(1 for item in entries if item["status"] == "deferred"),
            "intentionally_locked": sum(1 for item in entries if item["status"] == "intentionally_locked"),
            "open": sum(1 for item in entries if item["status"] == "open"),
        },
        "warnings": ["Deferred bug-ledger items remain review/report polish work."],
        "errors": [],
    }


def _dashboard(
    *,
    generated_at: str,
    env_files_loaded: list[str],
    audits: dict[str, dict[str, Any]],
    bug_ledger: dict[str, Any],
    test_run: dict[str, Any],
) -> dict[str, Any]:
    section_order = [
        ("smart_profiles", "Smart Profiles"),
        ("live_lock", "Live Lock Status"),
        ("requested_count_fill", "Requested Count Fill"),
        ("quote_freshness", "Quote Freshness"),
        ("plan_repair", "Plan Repair"),
        ("news_gate", "News Gate"),
        ("sandbox_buy", "Sandbox Buy"),
        ("sandbox_sell", "Sandbox Sell"),
        ("portfolio", "Portfolio Reporting"),
        ("email_report_quality", "Email/Report Quality"),
        ("etrade_preflight", "E*TRADE Preflight"),
        ("ops_failure", "Ops Failure Behavior"),
    ]
    sections = []
    for key, label in section_order:
        audit = audits.get(key)
        if not audit:
            continue
        sections.append(
            {
                "key": key,
                "label": label,
                "status": audit.get("status", "unknown"),
                "warning_count": len(audit.get("warnings") or []),
                "error_count": len(audit.get("errors") or []),
                "top_warnings": list(audit.get("warnings") or [])[:5],
                "top_errors": list(audit.get("errors") or [])[:5],
            }
        )
    open_bugs = [item for item in bug_ledger.get("entries", []) if item.get("status") == "open"]
    fixed_bugs = [item for item in bug_ledger.get("entries", []) if item.get("status") == "fixed"]
    deferred = [item for item in bug_ledger.get("entries", []) if item.get("status") == "deferred"]
    statuses = [section["status"] for section in sections] + [bug_ledger.get("status"), test_run.get("status")]
    status = "failed" if "failed" in statuses else "warnings" if any(item in {"warnings", "passed_with_warnings"} for item in statuses) else "passed"
    if status == "failed":
        next_phase = "Fix failed reliability checks before live-canary implementation."
    elif status == "warnings":
        next_phase = "Resolve or accept warnings before M27B design review; live trading remains locked."
    else:
        next_phase = "Reliability checks passed; proceed only to design review, with live trading still locked."
    return {
        "generated_at": generated_at,
        "product_brand": PRODUCT_BRAND,
        "status": status,
        "mode": "reliability_freeze_static_audit",
        "env_files_loaded": env_files_loaded,
        "sections": sections,
        "open_bugs": open_bugs,
        "fixed_bugs": fixed_bugs,
        "deferred_items": deferred,
        "bug_summary": bug_ledger.get("summary"),
        "test_run_status": test_run.get("status"),
        "next_recommended_phase": next_phase,
        "safety_statement": "No production place endpoint, live order placement, scanner, or provider call is performed by this reliability check.",
        "warnings": [warning for audit in audits.values() for warning in (audit.get("warnings") or [])][:40],
        "errors": [error for audit in audits.values() for error in (audit.get("errors") or [])][:40],
    }


def _write_report(out: Path, stem: str, payload: dict[str, Any], title: str) -> dict[str, str]:
    out.mkdir(parents=True, exist_ok=True)
    safe = redact(payload)
    json_path = out / f"{stem}.json"
    html_path = out / f"{stem}.html"
    json_path.write_text(json.dumps(safe, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    html_path.write_text(_render_html(title, safe), encoding="utf-8")
    return {"json": str(json_path), "html": str(html_path)}


def _render_html(title: str, payload: dict[str, Any]) -> str:
    status = html.escape(str(payload.get("status", "unknown")))
    summary_rows = []
    for key in ("generated_at", "status", "mode", "terminal_status", "fill_status", "payload_status", "result"):
        if key in payload:
            summary_rows.append(f"<tr><th>{html.escape(key)}</th><td>{html.escape(str(payload.get(key)))}</td></tr>")
    summary = "".join(summary_rows) or "<tr><td colspan='2'>No summary fields.</td></tr>"
    warnings = "".join(f"<li>{html.escape(str(item))}</li>" for item in payload.get("warnings", [])[:30]) or "<li>None</li>"
    errors = "".join(f"<li>{html.escape(str(item))}</li>" for item in payload.get("errors", [])[:30]) or "<li>None</li>"
    pretty = html.escape(json.dumps(payload, indent=2, sort_keys=True, default=str))
    return brand_text(
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>{html.escape(PRODUCT_BRAND)} {html.escape(title)}</title><link rel='icon' href='{favicon_data_uri()}'>"
        "<style>body{font-family:Arial,sans-serif;background:#f6f8fb;color:#111827;margin:0;padding:24px}"
        "main{max-width:1180px;margin:auto;background:white;border:1px solid #e5e7eb;border-radius:8px;padding:20px}"
        ".status{display:inline-block;padding:4px 8px;border-radius:6px;background:#eef2ff}"
        "table{border-collapse:collapse;width:100%;margin:12px 0}th,td{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left;vertical-align:top}"
        "pre{white-space:pre-wrap;background:#111827;color:#f9fafb;border-radius:8px;padding:14px;overflow:auto}"
        "</style></head><body><main>"
        f"<h1>{html.escape(PRODUCT_BRAND)} {html.escape(title)}</h1>"
        f"<p>Status: <strong class='status'>{status}</strong></p>"
        f"<table>{summary}</table>"
        f"<h2>Warnings</h2><ul>{warnings}</ul>"
        f"<h2>Errors</h2><ul>{errors}</ul>"
        f"<h2>Payload</h2><pre>{pretty}</pre>"
        "</main></body></html>"
    )


def _profile_args_for_resolution(profile: str, **overrides: Any) -> Namespace:
    confirmations = {
        "sandbox-5": {"confirm_sandbox_batch_place": True},
        "sell-all-sandbox": {"confirm_sandbox_sell": True},
        "prod-preview-1": {"confirm_production_preview": True},
        "prod-preview-drill-1": {"confirm_production_preview": True},
        "live-canary-dry-run": {"confirm_production_preview": True},
        "live-canary-1": {"confirm_live_canary": True},
        "live-5": {"confirm_live_place": True},
    }.get(profile, {})
    base: dict[str, Any] = {
        "smart_profile": profile,
        "profile_override": [],
        "profile_config": None,
        "explain_profile": False,
        "profile_dry_run": False,
        "confirm_sandbox_batch_place": False,
        "confirm_sandbox_sell": False,
        "confirm_production_preview": False,
        "confirm_live_canary": False,
        "confirm_live_place": False,
        "etrade_quote_env": "production",
        "sandbox_paper_ready_now": False,
    }
    base.update(confirmations)
    base.update(overrides)
    return Namespace(**base)


def _orders(payload: dict[str, Any]) -> list[dict[str, Any]]:
    orders = payload.get("orders") if isinstance(payload, dict) else []
    return [item for item in orders if isinstance(item, dict)] if isinstance(orders, list) else []


def _audit_payload(generated_at: str, warnings: list[str], errors: list[str], **extra: Any) -> dict[str, Any]:
    return {"generated_at": generated_at, "status": _status(warnings, errors), **extra, "warnings": warnings, "errors": errors}


def _file_summary(path_value: str | Path | None) -> dict[str, Any]:
    if not path_value:
        return {"exists": False, "path": None}
    path = Path(path_value)
    if not path.exists():
        return {"exists": False, "path": str(path), "size_bytes": 0, "modified_at": None}
    modified = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    return {"exists": True, "path": str(path), "size_bytes": path.stat().st_size, "modified_at": modified}


def _read_json(path_value: str | Path | None) -> Any:
    if not path_value:
        return None
    path = Path(path_value)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _status(warnings: list[str], errors: list[str]) -> str:
    if errors:
        return "failed"
    if warnings:
        return "warnings"
    return "passed"


def _number(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _first_present(data: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        value = data.get(key)
        if value is not None and value != "":
            return value
    return None


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    output: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            output.append(item)
    return output


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _bug(
    bug_id: str,
    title: str,
    severity: str,
    affected_profile: str,
    status: str,
    root_cause: str,
    fix_summary: str,
) -> dict[str, Any]:
    return {
        "bug_id": bug_id,
        "title": title,
        "severity": severity,
        "affected_profile": affected_profile,
        "affected_command": f"--smart-profile {affected_profile}" if affected_profile in profile_names() else affected_profile,
        "status": status,
        "root_cause": root_cause,
        "fix_summary": fix_summary,
        "tests_added": ["projects/alphahunter/local_ops/tests/test_reliability_check.py"],
        "verification_command": "python3 -m projects.alphahunter.local_ops.reliability_check --all",
        "known_limitations": "Runtime-sensitive behavior still requires a real profile run to fully prove provider/broker availability.",
    }


def _scan_report_paths_for_secrets(paths: list[Path]) -> dict[str, Any]:
    env_values = [value for value in os.environ.values() if value and len(value) >= 16]
    suspicious = re.compile(r"(oauth_token|oauth_token_secret|access_token|consumer_secret|api_token=|api_key=|accountIdKey)", re.I)
    leaks: list[dict[str, str]] = []
    for path in paths:
        if not path.exists() or ".secure." in path.name:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        if suspicious.search(text):
            leaks.append({"path": str(path), "reason": "secret-like field name found"})
            continue
        for value in env_values:
            if value in text:
                leaks.append({"path": str(path), "reason": "environment secret value found"})
                break
    return {"paths_scanned": [str(path) for path in paths if path.exists()], "leaks_detected": bool(leaks), "leaks": leaks}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=f"Run {PRODUCT_BRAND} reliability freeze audits.")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--smart-profiles", action="store_true")
    parser.add_argument("--sandbox", action="store_true")
    parser.add_argument("--providers", action="store_true")
    parser.add_argument("--reports", action="store_true")
    args = parser.parse_args(argv)
    result = run_reliability_check(
        all_checks=args.all,
        smart_profiles=args.smart_profiles,
        sandbox=args.sandbox,
        providers=args.providers,
        reports=args.reports,
    )
    print(f"{PRODUCT_BRAND} reliability status: {result.get('status')}")
    print("Dashboard: projects/alphahunter/output/reliability/latest_reliability_dashboard.html")
    return 0 if result.get("status") in {"passed", "warnings"} else 2


if __name__ == "__main__":
    raise SystemExit(main())
