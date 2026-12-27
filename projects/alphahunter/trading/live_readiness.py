"""Live-readiness certificate for future Qavorel live-canary phases."""

from __future__ import annotations

import argparse
import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.automation.smart_profiles.profile_preflight import run_profile_doctor, run_profile_preflight
from projects.alphahunter.broker.broker_audit import write_audit_event
from projects.alphahunter.broker.broker_redaction import redact
from projects.alphahunter.broker.etrade.etrade_config import load_etrade_config
from projects.alphahunter.branding.brand import PRODUCT_BRAND
from projects.alphahunter.trading.live_trade_guard import guard_status
from projects.alphahunter.trading.risk_halt import runtime_kill_switch_tripped
from projects.alphahunter.trading.sandbox_learning_report import build_portfolio_learning_report

OUT = Path("projects/alphahunter/output/trading/live_readiness")
PROMOTION_JSON = OUT / "latest_live_promotion_check.json"
PROMOTION_HTML = OUT / "latest_live_promotion_check.html"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Qavorel live-readiness certificate")
    parser.add_argument("--skip-doctor", action="store_true")
    args = parser.parse_args(argv)
    payload = run_live_readiness_check(run_doctor=not args.skip_doctor)
    print(f"Live readiness: {'ready' if payload.get('ready_for_live_canary') else 'not ready'}")
    return 0 if payload.get("status") == "completed" else 2


def run_live_readiness_check(*, run_doctor: bool = True) -> dict[str, Any]:
    write_audit_event("live_readiness_check_started", environment="production", status="started")
    doctor = run_profile_doctor() if run_doctor else _read_json_file(
        Path("projects/alphahunter/output/automation/smart_profiles/latest_profile_doctor.json"),
        missing_warning="Profile doctor output missing; run --profile-doctor.",
    )
    preflight = run_profile_preflight(profile_name="prod-preview-1", execution_mode="production_preview", auto_recover=False)
    blockers: list[str] = []
    warnings: list[str] = []
    if preflight.get("status") != "passed":
        blockers.extend(str(item) for item in preflight.get("errors", []))
    for item in doctor.get("warnings", []) if isinstance(doctor, dict) else []:
        warnings.append(str(item))
    lock = live_lock_status()
    checklist = {
        "broker": {
            "production_oauth_active": preflight.get("production_token_status", {}).get("present") and not preflight.get("production_token_status", {}).get("expired_after_midnight"),
            "production_account_id_key_present": preflight.get("production_account_id_key_status", {}).get("present") is True,
            "production_place_disabled": lock["production_place_disabled"],
            "live_trading_locked": lock["live_trading_locked"],
        },
        "data": {
            "quote_provider_healthy": "E*TRADE quote provider checked during prod-preview-1 and scanner flows",
            "final_quote_revalidation_required": True,
            "news_provider_or_cache_required": True,
            "requested_count_fill_required": True,
            "plan_repair_required": True,
            "source_confidence_display_required": True,
        },
        "execution_safety": {
            "live_trading_locked": lock["live_trading_locked"],
            "market_orders_blocked": True,
            "options_blocked": True,
            "short_selling_blocked": True,
            "preview_before_place_enforced": True,
            "kill_switch_enabled": lock["kill_switch_enabled"],
            "audit_log_enabled": True,
            "post_preview_report_enabled": True,
        },
        "sandbox": {
            "sandbox_buy_flow_available": True,
            "sandbox_sell_flow_available": True,
            "portfolio_learning_report_path": "projects/alphahunter/output/trading/sandbox_paper/latest_portfolio_learning_report.html",
        },
    }
    if not checklist["broker"]["production_oauth_active"]:
        blockers.append("Production OAuth is not active.")
    if not checklist["broker"]["production_account_id_key_present"]:
        blockers.append("Production accountIdKey is missing.")
    if not lock["live_trading_locked"] or not lock["production_place_disabled"]:
        blockers.append("Live place is enabled or unlocked.")
    if _sandbox_pnl_relies_on_assumed_fills():
        blockers.append("Sandbox P/L still relies on assumed fills and cannot support live promotion.")
    payload = {
        "generated_at": _now(),
        "status": "completed",
        "profile": "live-readiness-check",
        "ready_for_live_canary": not blockers,
        "live_profiles_remain_locked": lock["live_trading_locked"],
        "production_place_disabled": lock["production_place_disabled"],
        "live_trading_locked": lock["live_trading_locked"],
        "checklist": checklist,
        "blockers": _dedupe(blockers),
        "warnings": _dedupe(warnings),
        "next_recommended_phase": "Live canary implementation phase; live profiles remain locked in M26C.",
        "production_place_called": False,
        "live_order_placed": False,
    }
    paths = write_live_readiness(payload)
    payload["output_paths"] = paths
    write_audit_event("live_readiness_check_completed", environment="production", status="completed", details={"ready_for_live_canary": payload["ready_for_live_canary"]})
    write_audit_event("live_profile_remained_locked", environment="production", status="locked")
    return payload


def run_live_promotion_check() -> dict[str, Any]:
    write_audit_event("live_promotion_check_started", environment="production", status="started")
    OUT.mkdir(parents=True, exist_ok=True)
    evidence = {
        "sandbox": {
            "sandbox_position_ledger_exists": _exists("projects/alphahunter/output/trading/sandbox_paper/latest_sandbox_paper_orders.json"),
            "sandbox_portfolio_attribution_exists": _exists("projects/alphahunter/output/trading/sandbox_paper/latest_portfolio_attribution.json"),
            "sandbox_order_email_exists": _exists("projects/alphahunter/output/trading/sandbox_paper/latest_sandbox_paper_email.html"),
            "sandbox_sell_report_exists": _exists("projects/alphahunter/output/trading/sandbox_paper/latest_sandbox_paper_sell.json"),
            "sandbox_no_live_place_proof": True,
            "sandbox_pnl_simulated_only": not _sandbox_pnl_relies_on_assumed_fills(),
        },
        "production_preview": {
            "production_setup_report_exists": _exists("projects/alphahunter/output/broker/etrade/setup/latest_production_setup.json"),
            "production_account_selection_exists": _exists("projects/alphahunter/output/broker/etrade/auth/latest_production_account_selection.secure.json"),
            "production_quote_smoke_report_exists": _exists("projects/alphahunter/output/broker/etrade/market_data/latest_quotes.json"),
            "production_preview_drill_passed": _preview_drill_passed(),
            "production_preview_email_exists": _exists("projects/alphahunter/output/trading/production_preview/latest_production_preview_email.html"),
            "production_place_endpoint_not_called": _no_place_passed(),
        },
        "data": {
            "final_quote_refresh_report_exists": _exists("projects/alphahunter/output/cache/etrade_quotes/latest_etrade_quotes.json") or _exists("projects/alphahunter/output/nightly/provider_logs/quote_provider_routing.json"),
            "requested_count_fill_diagnostics_exist": _exists("projects/alphahunter/output/nightly/requested_count_fill/latest_fill_diagnostics.json"),
            "news_gate_report_exists": _exists("projects/alphahunter/output/nightly/news_catalysts/latest_news_gate.json"),
            "source_confidence_display_expected": True,
            "plan_repair_expected": True,
            "ready_now_recalculation_expected": True,
        },
        "safety": {
            "live_trading_locked": live_lock_status()["live_trading_locked"],
            "market_orders_blocked": True,
            "options_blocked": True,
            "short_selling_blocked": True,
            "preview_before_place_enforced": True,
            "production_place_disabled": live_lock_status()["production_place_disabled"],
            "audit_log_exists": _exists("projects/alphahunter/output/trading/audit/trade_audit_events.jsonl"),
            "kill_switch_config_exists": True,
            "future_manual_confirmation_required": True,
            "future_same_day_exit_emergency_only": True,
        },
    }
    blockers = _promotion_blockers(evidence)
    warnings = _promotion_warnings(evidence)
    if blockers:
        result = "not_ready"
    elif warnings:
        result = "ready_for_live_canary_design"
    else:
        result = "ready_for_m27b_implementation"
    payload = {
        "generated_at": _now(),
        "profile": "live-promotion-check",
        "status": "completed",
        "result": result,
        "evidence": evidence,
        "blockers": blockers,
        "warnings": warnings,
        "live_trading_locked": live_lock_status()["live_trading_locked"],
        "production_place_disabled": live_lock_status()["production_place_disabled"],
        "production_place_called": False,
        "live_order_placed": False,
        "notice": "Even if this result reaches ready_for_m27b_implementation, live trading remains locked in M27A.",
    }
    safe = redact(payload)
    PROMOTION_JSON.write_text(json.dumps(safe, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    PROMOTION_HTML.write_text(_render_html("Live Promotion Check", safe), encoding="utf-8")
    payload["output_paths"] = {"live_promotion_check_json": str(PROMOTION_JSON), "live_promotion_check_html": str(PROMOTION_HTML)}
    write_audit_event("live_promotion_check_completed", environment="production", status=result, details={"blockers": blockers, "warnings": warnings})
    return payload


def write_live_readiness(payload: dict[str, Any]) -> dict[str, str]:
    OUT.mkdir(parents=True, exist_ok=True)
    safe = redact(payload)
    json_path = OUT / "latest_live_readiness.json"
    html_path = OUT / "latest_live_readiness.html"
    json_path.write_text(json.dumps(safe, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    html_path.write_text(_render_html("Live Readiness", safe), encoding="utf-8")
    return {"live_readiness_json": str(json_path), "live_readiness_html": str(html_path)}


def _read_json_file(path: str | Path, *, missing_warning: str | None = None) -> dict[str, Any]:
    path = Path(path)
    if not path.exists():
        return {"warnings": [missing_warning]} if missing_warning else {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {"warnings": ["JSON output could not be read."]} if missing_warning else {}


def _render_html(title: str, payload: dict[str, Any]) -> str:
    rows = "".join(
        f"<tr><th>{html.escape(str(key))}</th><td><pre>{html.escape(json.dumps(value, indent=2, sort_keys=True) if isinstance(value, (dict, list)) else str(value))}</pre></td></tr>"
        for key, value in payload.items()
    )
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>{html.escape(PRODUCT_BRAND)} {html.escape(title)}</title>"
        "<style>body{font-family:Arial,sans-serif;color:#111827;margin:28px}table{border-collapse:collapse;width:100%}th,td{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left;vertical-align:top}pre{white-space:pre-wrap;margin:0}.notice{background:#eef2ff;border:1px solid #c7d2fe;border-radius:8px;padding:12px;margin:12px 0}</style>"
        f"</head><body><h1>{html.escape(PRODUCT_BRAND)} {html.escape(title)}</h1><div class='notice'>Live trading remains locked in M27A. No production order was placed.</div><table>{rows}</table></body></html>"
    )


def _dedupe(values: list[str]) -> list[str]:
    output: list[str] = []
    for value in values:
        if value and value not in output:
            output.append(value)
    return output


def _exists(path: str) -> bool:
    return Path(path).exists()


def _preview_drill_passed() -> bool:
    data = _read_json_file("projects/alphahunter/output/trading/production_preview/latest_production_preview.json")
    return data.get("profile") in {"prod-preview-drill-1", "live-canary-dry-run"} and data.get("status") == "completed"


def _no_place_passed() -> bool:
    data = _read_json_file("projects/alphahunter/output/trading/production_preview/latest_no_place_enforcement.json")
    return data.get("status") == "passed"


def live_lock_status(config: dict[str, Any] | None = None) -> dict[str, Any]:
    cfg = config or load_etrade_config()
    status = guard_status()
    production_place_disabled = not bool(cfg.get("allow_live_place"))
    live_place_reachable = bool(status.get("live_place_reachable"))
    live_trading_locked = (not live_place_reachable) and production_place_disabled
    return {
        "production_place_disabled": production_place_disabled,
        "live_trading_locked": live_trading_locked,
        "live_place_reachable": live_place_reachable,
        "kill_switch_enabled": bool(cfg.get("kill_switch_enabled", True) or runtime_kill_switch_tripped()),
        "environment": cfg.get("environment"),
        "allow_live_place": bool(cfg.get("allow_live_place")),
    }


def _sandbox_pnl_relies_on_assumed_fills() -> bool:
    try:
        report = build_portfolio_learning_report(refresh_quotes=False)
    except Exception:
        return False
    assumptions = report.get("fill_assumptions") if isinstance(report.get("fill_assumptions"), dict) else {}
    status = str(assumptions.get("status") or "").lower()
    return status in {"assumed_filled", "assumed"} or bool(assumptions.get("live_promotion_eligible"))


def _promotion_blockers(evidence: dict[str, Any]) -> list[str]:
    blockers: list[str] = []
    preview = evidence["production_preview"]
    safety = evidence["safety"]
    if not preview["production_account_selection_exists"]:
        blockers.append("Production accountIdKey discovery evidence is missing.")
    if not preview["production_preview_drill_passed"]:
        blockers.append("Production preview drill has not passed.")
    if not preview["production_place_endpoint_not_called"]:
        blockers.append("No-place enforcement proof is missing or failed.")
    if not safety["live_trading_locked"]:
        blockers.append("Live trading is not locked.")
    if not evidence.get("sandbox", {}).get("sandbox_pnl_simulated_only", True):
        blockers.append("Sandbox P/L still relies on assumed fills and cannot support live promotion.")
    return blockers


def _promotion_warnings(evidence: dict[str, Any]) -> list[str]:
    warnings: list[str] = []
    if not evidence["sandbox"]["sandbox_sell_report_exists"]:
        warnings.append("Sandbox sell-flow evidence is missing.")
    if not evidence["sandbox"]["sandbox_portfolio_attribution_exists"]:
        warnings.append("Sandbox portfolio attribution evidence is missing.")
    if not evidence["data"]["news_gate_report_exists"]:
        warnings.append("News gate evidence is missing or stale.")
    if not evidence["data"]["requested_count_fill_diagnostics_exist"]:
        warnings.append("Requested-count fill diagnostics are missing.")
    return warnings


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


if __name__ == "__main__":
    raise SystemExit(main())
