"""Quality checks for the Qavorel artifact dashboard."""

from __future__ import annotations

import html
import json
import re
import urllib.request
from pathlib import Path
from typing import Any

from projects.alphahunter.automation.digest.digest_safety import scan_dashboard_ui_copy

from .dashboard_config import (
    CSS_PATH,
    DASHBOARD_ACTION_AUDIT_JSON,
    JS_PATH,
    LATEST_DASHBOARD_DATA,
    LATEST_DASHBOARD_HTML,
    LATEST_DASHBOARD_QUALITY_HTML,
    LATEST_DASHBOARD_QUALITY_JSON,
    OUTPUT_DATA,
    OUTPUT_HTML,
    QUALITY_HTML,
    QUALITY_JSON,
    SCREEN_LABELS,
)


SECRET_PATTERNS = [
    re.compile(r"oauth[_-]?token", re.IGNORECASE),
    re.compile(r"consumer[_-]?secret", re.IGNORECASE),
    re.compile(r"accountIdKey", re.IGNORECASE),
    re.compile(r"-----BEGIN [A-Z ]+PRIVATE KEY-----"),
]

BROKER_ENDPOINT_PATTERNS = [
    "/orders/place",
    "/orders/preview",
    "apisb.etrade.com",
    "api.etrade.com",
    "oauth/access_token",
    "oauth/request_token",
]

RAW_ENUM_RE = re.compile(r"\b[a-z]+_[a-z0-9_]+\b")


def run_dashboard_quality(
    *,
    html_path: str | Path = LATEST_DASHBOARD_HTML,
    js_path: str | Path = JS_PATH,
    data_path: str | Path | None = LATEST_DASHBOARD_DATA,
    write: bool = True,
    serve_check_url: str | None = None,
) -> dict[str, Any]:
    html_path = Path(html_path)
    js_path = Path(js_path)
    data_path_obj = Path(data_path) if data_path is not None else None
    if data_path_obj == LATEST_DASHBOARD_DATA and html_path.parent != LATEST_DASHBOARD_HTML.parent:
        sibling_data = html_path.parent / OUTPUT_DATA.name
        if sibling_data.exists():
            data_path_obj = sibling_data
    html_text = html_path.read_text(encoding="utf-8") if html_path.exists() else ""
    js_text = js_path.read_text(encoding="utf-8") if js_path.exists() else ""
    css_text = CSS_PATH.read_text(encoding="utf-8") if CSS_PATH.exists() else ""
    runner_text = Path("projects/alphahunter/dashboard/dashboard_action_runner.py").read_text(encoding="utf-8") if Path("projects/alphahunter/dashboard/dashboard_action_runner.py").exists() else ""
    server_text = Path("projects/alphahunter/dashboard/dashboard_server.py").read_text(encoding="utf-8") if Path("projects/alphahunter/dashboard/dashboard_server.py").exists() else ""
    data_text = data_path_obj.read_text(encoding="utf-8") if data_path_obj and data_path_obj.exists() else ""
    combined = "\n".join([html_text, js_text, data_text])

    data: dict[str, Any] = {}
    if data_text:
        try:
            loaded = json.loads(data_text)
            data = loaded if isinstance(loaded, dict) else {}
        except Exception:
            data = {}
    action_types = {item.get("action_type") for item in data.get("actions", []) if isinstance(item, dict)}

    checks: list[dict[str, Any]] = []
    warnings: list[str] = []
    _check(checks, "dashboard_html_generated", html_path.exists())
    _check(checks, "dashboard_state_json_generated", data_path_obj is not None and data_path_obj.exists())
    _check(checks, "all_12_screen_labels_present", all(label in html_text or label in js_text for label in SCREEN_LABELS))
    for label in SCREEN_LABELS:
        _check(checks, f"screen_present:{label}", label in html_text or label in js_text)
    _check(checks, "sidebar_nav_has_12_tabs", html_text.count('class="nav-item"') >= 12)
    _check(checks, "data_injected_in_html", 'id="qavorel-dashboard-data"' in html_text)
    _check(checks, "real_or_mock_dashboard_mode", data.get("dashboard_mode") in {"real_artifacts", "mock_data", "mockup_static"} or not data_text)
    _check(checks, "home_has_latest_run_summary", "latest_run_summary" in data or data.get("dashboard_mode") in {"mock_data", "mockup_static"} or not data_text)
    _check(checks, "action_log_present", "Action Log" in html_text and "SCREENS.actionlog" in js_text and "actionLog" in data if data_text else True)
    _check(checks, "home_shows_live_locked", "Live trading locked" in html_text or "Live trading is locked" in js_text or data.get("live_trading_status") == "locked")
    home_source = _home_screen_source(js_text)
    home_data = data.get("home") if isinstance(data.get("home"), dict) else {}
    _check(checks, "home_refresh_data_button_present", "refresh_home_data" in home_source and "Refresh Data" in home_source)
    _check(checks, "home_refresh_action_post_only", "refresh_home_data" in {item.get("action_type") for item in data.get("actions", []) if isinstance(item, dict)} if data_text else "refresh_home_data" in js_text)
    _check(checks, "home_has_spy_live_widget", "SPY Live" in home_source and ("spyLive" in home_data or data.get("dashboard_mode") in {"mock_data", "mockup_static"} or not data_text))
    _check(checks, "home_has_market_movers", "Top 5 Market Movers" in home_source)
    _check(checks, "home_has_market_losers", "Top 5 Market Losers" in home_source)
    _check(checks, "home_has_market_news", "Market News" in home_source and "sp500News" in home_source)
    _check(checks, "home_has_sector_news", "Sector-Specific News" in home_source)
    _check(checks, "home_market_widgets_show_freshness", "freshnessBadgeFull" in home_source and all(token in home_source for token in ["freshness_status", "provider"]))
    _check(checks, "home_has_sandbox_pl", "Sandbox Open P/L" in home_source and "sandboxPLCard" in home_source)
    _check(checks, "home_has_live_pl_locked_placeholder", "N/A - Live Locked" in data_text or "N/A - Live Locked" in js_text)
    _check(checks, "home_action_needed_fix_buttons", "homeActionRows" in js_text and "action_type" in home_source and "action-controls" in js_text)
    _check(checks, "home_safe_next_actions_no_place", "Place Sandbox Batch" not in home_source and "data-action-type=\"production_place\"" not in home_source and "data-action-type=\"live_place\"" not in home_source)
    _check(checks, "home_no_giant_live_locked_card", "card safety" not in home_source and "Live Trading</h3>" not in home_source)
    _check(checks, "home_no_later_phase_note", "Later phase" not in home_source)
    _check(checks, "production_place_disabled", data.get("production_place_enabled") is False or not data_text)
    _check(checks, "research_run_button_present", 'data-action-type="run_research"' in js_text and "Run Research" in js_text)
    _check(checks, "research_ag_grid_present", "ag-grid-community" in html_text and "integrity=" in html_text and "cdn.jsdelivr.net" not in html_text and "mountResearchGrid" in js_text and "researchGrid" in js_text)
    _check(checks, "research_summary_cards_present", "summaryCards" in data.get("research", {}) and "Research Ideas" in js_text and "Duplicates Merged" in js_text)
    _check(checks, "research_notice_banners_absent", "Research candidates are ideas, not execution tickets" not in js_text and "Many candidates have incomplete freshness data" not in js_text)
    _check(checks, "research_filter_chips_absent", "researchFilterChips" not in js_text and "data-research-filter" not in js_text)
    _check(checks, "research_evidence_drawer_present", "researchEvidenceDrawer" in js_text and "Advanced raw evidence" in js_text)
    _check(checks, "research_default_table_clean", _research_primary_fields_clean(data))
    _check(checks, "research_duplicate_tickers_merged", _research_duplicates_merged(data))
    _check(checks, "research_next_step_present", _research_next_steps_present(data))
    _check(checks, "research_page_has_no_place_order_button", "Place Sandbox" not in _research_screen_source(js_text) and "Place Live" not in _research_screen_source(js_text))
    research_copy = _research_screen_source(js_text) + "\n" + json.dumps(data.get("research", {}), sort_keys=True)
    _check(checks, "research_ui_banned_phrases_absent", not scan_dashboard_ui_copy(research_copy))
    earnings_source = _earnings_screen_source(js_text)
    _check(checks, "earnings_page_has_date_picker", 'id="earningsDate"' in earnings_source and 'type="date"' in earnings_source)
    _check(checks, "earnings_page_has_analyze_button", "Analyze Earnings" in earnings_source and "analyze_earnings_date" in earnings_source)
    _check(checks, "earnings_analyze_action_registered", "analyze_earnings_date" in action_types if data_text else "analyze_earnings_date" in js_text)
    _check(checks, "earnings_post_event_recheck_present", "post_event_earnings_recheck" in earnings_source)
    _check(checks, "earnings_no_hold_badge_present", "No Hold Through Earnings" in earnings_source)
    _check(checks, "earnings_grouped_sections_present", all(text in earnings_source for text in ["Setup Candidates", "Analysis Only - Event Risk", "Post-Earnings Reaction Watch", "Blocked / Skipped"]))
    _check(checks, "earnings_compact_empty_state", "earnings-empty" in js_text and "e-ico" not in earnings_source)
    _check(checks, "earnings_detail_drawer_present", "openEarningsDrawer" in js_text and "Raw Evidence" in earnings_source)
    _check(checks, "earnings_result_context_present", "Showing earnings results for" in js_text and "Results date:" in earnings_source)
    _check(checks, "earnings_ticker_analysis_row_action", "data-action-type=\"analyze_ticker\"" in js_text and "data-ticker" in js_text)
    _check(checks, "earnings_row_actions_compact_icon_grid", "earnings-row-actions" in js_text and "action-icon-btn" in js_text)
    _check(checks, "earnings_actions_delegated", "screen.addEventListener('click'" in js_text and "closest('[data-action-type]')" in js_text)
    _check(checks, "earnings_post_event_empty_explained", "No post-earnings reaction candidates for the selected results date yet" in js_text)
    _check(checks, "earnings_no_direct_place_buttons", "Place Sandbox Batch" not in earnings_source and "Production Place" not in earnings_source and "Live Place" not in earnings_source)
    _check(checks, "earnings_live_orders_locked", (data.get("earnings", {}).get("live_orders_count", data.get("earnings", {}).get("liveOrders", 0)) in {0, "0", None}) if data_text else True)
    _check(checks, "earnings_setup_zero_explained", _earnings_setup_zero_explained(data) if data_text else "No eligible setup candidates for this date" in earnings_source)
    _check(checks, "earnings_primary_labels_human", _earnings_primary_labels_human(data) if data_text else True)
    _check(checks, "earnings_actions_post_only_runner", "analyze_earnings_date" in runner_text and "post_event_earnings_recheck" in runner_text and "subprocess.run(command.args" in runner_text)
    _check(checks, "execution_fill_counts_present", all(text in js_text for text in ["Requested", "Eligible built", "Released", "Placed"]))
    sandbox_source = _sandbox_screen_source(js_text)
    _check(checks, "sandbox_purpose_block_absent", "Sandbox Trading lets you preview and place sandbox-only paper buy/sell orders" not in sandbox_source and "workflow-chip-row" not in sandbox_source)
    _check(checks, "sandbox_workflow_steppers_absent", "workflowStepper" not in sandbox_source and "Select Positions" not in sandbox_source and "Place Sell" not in sandbox_source)
    _check(checks, "sandbox_sell_filter_chips_absent", all(text not in sandbox_source for text in ["Winners", "Losers", "News warning", "Sector headwind", "Selected</button>"]))
    _check(checks, "sandbox_candidate_source_present", "Candidate source" in sandbox_source and "Fresh execution fill" in sandbox_source)
    _check(checks, "sandbox_auto_quantity_explained", "Auto - risk-based sizing from configured limits" in sandbox_source)
    _check(checks, "sandbox_preview_result_panel_present", "Buy Preview Results" in sandbox_source and "No preview run yet" in js_text and "Eligible" in js_text)
    _check(checks, "sandbox_place_checklists_absent", "Place Sandbox Batch Checklist" not in sandbox_source and "Place Sandbox Sell Checklist" not in sandbox_source and "Confirmation phrase" not in sandbox_source)
    _check(checks, "sandbox_safety_checklist_absent", "Safety Checklist" not in sandbox_source and "Open Action Audit" not in sandbox_source and "Environment: Sandbox" not in sandbox_source)
    _check(checks, "sandbox_sell_table_has_pl_return", "sell-table" in sandbox_source and "P/L" in sandbox_source and "Return" in sandbox_source)
    _check(checks, "sandbox_sell_table_lean_columns", all(text not in sandbox_source for text in ["Review note", "<th>Sector</th>", "<th>Sentiment</th>", "<th>Quote</th>"]))
    _check(checks, "sandbox_empty_sell_preview_absent", "No sell preview run yet" not in sandbox_source)
    _check(checks, "sandbox_recent_activity_present", "Recent Sandbox Activity" in js_text)
    _check(checks, "sandbox_recent_activity_scroll_safe", "activity-row" in js_text and "compact-table" not in sandbox_source and ".sandbox-layout > *" in css_text and "min-width: 0" in css_text)
    _check(checks, "sandbox_place_visually_gated", "Place is disabled until preview passes" in js_text and "confirmSandboxPlace" in html_text)
    _check(checks, "sandbox_place_server_gated_after_preview", "sandbox_place_from_preview" in js_text and "latestSandboxPreviewId" in js_text and "confirmation_phrase" in js_text)
    _check(checks, "sandbox_actions_use_dashboard_runner", "sandbox_preview" in runner_text and "sandbox_sell_preview" in runner_text and "sandbox_place_from_preview" in runner_text)
    _check(checks, "sandbox_primary_ui_no_raw_enum_labels", all(label not in sandbox_source for label in ["blocked_partial_batch", "sandbox_preview ->", "sandbox_place ->", "production_endpoint_used_false", "live_orders_placed_0"]))
    _check(checks, "sandbox_no_production_or_live_place_buttons", "Production Place" not in sandbox_source and "Live Place" not in sandbox_source and "data-action-type=\"production_place\"" not in sandbox_source and "data-action-type=\"live_place\"" not in sandbox_source)
    _check(checks, "live_place_buttons_disabled", "Place Live Canary" in js_text and "data-locked" in js_text)
    _check(checks, "production_place_action_absent", "production_place" not in action_types)
    _check(checks, "live_place_action_locked", all(not item.get("enabled_in_action_server_mode") for item in data.get("actions", []) if isinstance(item, dict) and item.get("action_type") == "live_place") if data_text else True)
    _check(checks, "provider_health_screen_exists", "Provider Health" in html_text and "SCREENS.providers" in js_text)
    _check(checks, "broker_connections_section_present", "Broker Connections" in js_text and "E*TRADE Connection" in js_text or "Fix E*TRADE Connection" in js_text)
    _check(checks, "etrade_fix_connection_button_present", "etrade_fix_connection" in js_text and "Fix E*TRADE Connection" in js_text)
    _check(checks, "etrade_verifier_input_present", "Verifier / PIN from E*TRADE" in js_text and "etrade-verifier-input" in js_text and "Complete Connection" in js_text)
    _check(checks, "etrade_verifier_not_called_checkbox", "Verifier / PIN from E*TRADE" in js_text and "checkbox" not in _provider_screen_source(js_text).lower())
    _check(checks, "etrade_dashboard_actions_registered", all(action in action_types for action in ["etrade_fix_connection", "etrade_start_manual_oauth_login", "etrade_submit_oauth_verifier", "etrade_test_quote"]) if data_text else all(action in js_text for action in ["etrade_fix_connection", "etrade_start_manual_oauth_login", "etrade_submit_oauth_verifier", "etrade_test_quote"]))
    _check(checks, "etrade_frontend_no_direct_api_calls", not any(endpoint in js_text for endpoint in ["apisb.etrade.com", "api.etrade.com", "/oauth/request_token", "/oauth/access_token", "/oauth/renew_access_token"]))
    _check(checks, "etrade_oauth_uses_post_only_dashboard_action", "method: 'POST'" in js_text and "ACTION_ENDPOINT" in js_text and "GET action mutation is not allowed" in server_text)
    _check(checks, "reports_screen_exists", "SCREENS.reports" in js_text)
    _check(checks, "action_server_disabled_warning_available", "Action server disabled" in js_text or "Action server disabled" in html_text)
    _check(checks, "action_server_enabled_banner_absent", "Action server enabled." not in js_text and "Action server enabled." not in html_text)
    _check(checks, "no_secrets", not any(pattern.search(combined) for pattern in SECRET_PATTERNS))
    _check(checks, "no_direct_broker_endpoints", not any(pattern in js_text for pattern in BROKER_ENDPOINT_PATTERNS))
    _check(checks, "no_absolute_local_paths", "file://" not in combined and "/Users/" not in combined)
    _check(checks, "no_alphahunter_branding", "AlphaHunter" not in combined)
    _check(checks, "mock_data_not_duplicated_in_js", "const DATA = {" not in js_text and "Embedded sample data" not in js_text)
    _check(checks, "no_frontend_shell_execution", not any(token in js_text for token in ["child_process", "exec(", "eval(", "Function("]))
    _check(checks, "action_endpoint_scoped", "fetch(" not in js_text or "/api/actions" in js_text)
    _check(checks, "post_only_action_endpoint_scoped", "method: 'POST'" not in js_text or "ACTION_ENDPOINT" in js_text)
    _check(checks, "no_get_mutating_action_route", "?action=" not in js_text and "method: 'GET'" not in js_text)
    _check(checks, "runner_never_uses_shell_true", "shell=True" not in runner_text)
    _check(checks, "server_binds_localhost", '("127.0.0.1", int(port))' in server_text and "0.0.0.0" not in server_text)
    if data.get("dashboard_actions_enabled"):
        _check(checks, "dashboard_action_audit_exists", DASHBOARD_ACTION_AUDIT_JSON.exists())
    else:
        warnings.append("Action server disabled. Restart with --dashboard-actions-enabled to run approved workflows.")
    _check_report_links(checks, data)

    if serve_check_url:
        try:
            with urllib.request.urlopen(serve_check_url, timeout=3) as response:
                served = response.status == 200 and b"Qavorel Dashboard" in response.read(20000)
        except Exception:
            served = False
        _check(checks, "localhost_server_serves_dashboard", served)

    if data_text:
        warnings.extend(_dashboard_state_warnings(data))
        warnings.extend(_research_quality_warnings(data))

    failures = [item for item in checks if item["status"] == "failed"]
    payload = {
        "status": "passed" if not failures else "failed",
        "checks": checks,
        "failures": failures,
        "warnings": warnings,
        "html_path": str(html_path),
        "js_path": str(js_path),
        "data_path": str(data_path_obj) if data_path_obj else None,
    }
    if write:
        _write_quality(payload, html_path=html_path)
    return payload


def _check_report_links(checks: list[dict[str, Any]], data: dict[str, Any]) -> None:
    reports = data.get("reports") if isinstance(data.get("reports"), list) else []
    broken = []
    for report in reports:
        if not isinstance(report, dict):
            continue
        href = str(report.get("href") or "")
        if not href or href.startswith("#"):
            continue
        artifact_href = href[3:] if href.startswith("../") else href
        path = Path("projects/alphahunter/output") / artifact_href
        if not path.exists():
            broken.append(href)
    _check(checks, "report_center_links_resolve", not broken, ", ".join(broken[:5]))


def _dashboard_state_warnings(data: dict[str, Any]) -> list[str]:
    warnings = []
    for item in data.get("warnings", [])[:20]:
        warnings.append(str(item))
    execution = data.get("executionFill") if isinstance(data.get("executionFill"), dict) else {}
    if execution and int(execution.get("requested") or 0) > int(execution.get("eligibleTickets") or 0):
        warnings.append("Execution fill underfilled in latest artifact.")
    earnings = data.get("earnings") if isinstance(data.get("earnings"), dict) else {}
    if earnings and int(earnings.get("setupPlans") or 0) == 0 and int(earnings.get("liquidityPassed") or 0) > 0:
        warnings.append("Earnings liquidity passed candidates have zero setup plans.")
    sentiment = data.get("sentiment") if isinstance(data.get("sentiment"), dict) else {}
    if sentiment and sentiment.get("marketRegime") == "Unknown":
        warnings.append("Market sentiment is missing or unknown.")
    return warnings


def _research_screen_source(js_text: str) -> str:
    if "SCREENS.research" not in js_text:
        return ""
    section = js_text.split("SCREENS.research", 1)[1]
    return section.split("/* ---- EXECUTION", 1)[0]


def _home_screen_source(js_text: str) -> str:
    if "SCREENS.home" not in js_text:
        return ""
    section = js_text.split("SCREENS.home", 1)[1]
    return section.split("/* ---- ANALYZE", 1)[0]


def _sandbox_screen_source(js_text: str) -> str:
    if "SCREENS.sandbox" not in js_text:
        return ""
    section = js_text.split("SCREENS.sandbox", 1)[1]
    return section.split("/* ---- LIVE", 1)[0]


def _earnings_screen_source(js_text: str) -> str:
    if "SCREENS.earnings" not in js_text:
        return ""
    section = js_text.split("SCREENS.earnings", 1)[1]
    return section.split("/* ---- SENTIMENT", 1)[0]


def _provider_screen_source(js_text: str) -> str:
    if "SCREENS.providers" not in js_text:
        return ""
    section = js_text.split("SCREENS.providers", 1)[1]
    return section.split("/* ---- REPORTS", 1)[0]


def _research_candidates(data: dict[str, Any]) -> list[dict[str, Any]]:
    research = data.get("research") if isinstance(data.get("research"), dict) else {}
    candidates = research.get("candidates") if isinstance(research.get("candidates"), list) else []
    return [row for row in candidates if isinstance(row, dict)]


def _research_primary_fields_clean(data: dict[str, Any]) -> bool:
    primary_fields = [
        "source_display",
        "research_action",
        "execution_readiness",
        "trend_view",
        "news_label",
        "quote_freshness",
        "news_freshness",
        "ohlcv_freshness",
        "next_step",
    ]
    for row in _research_candidates(data):
        if str(row.get("research_action", "")).lower() == "rejected":
            return False
        if "entry zone" in str(row.get("trend_view", "")).lower():
            return False
        for field in primary_fields:
            value = str(row.get(field, ""))
            if RAW_ENUM_RE.search(value):
                return False
    return True


def _research_duplicates_merged(data: dict[str, Any]) -> bool:
    tickers = [str(row.get("ticker", "")).upper() for row in _research_candidates(data)]
    return len(tickers) == len(set(tickers))


def _research_next_steps_present(data: dict[str, Any]) -> bool:
    candidates = _research_candidates(data)
    return bool(candidates) and all(str(row.get("next_step") or "").strip() for row in candidates)


def _earnings_setup_zero_explained(data: dict[str, Any]) -> bool:
    earnings = data.get("earnings") if isinstance(data.get("earnings"), dict) else {}
    setup = int(earnings.get("setup_plan_count") or earnings.get("setupPlans") or 0)
    liquidity = int(earnings.get("liquidity_passed_count") or earnings.get("liquidityPassed") or 0)
    if setup != 0 or liquidity <= 0:
        return True
    text = json.dumps(earnings)
    return "Liquidity passed candidates did not receive setup plans" in text or "No eligible setup candidates for this date" in text


def _earnings_primary_labels_human(data: dict[str, Any]) -> bool:
    earnings = data.get("earnings") if isinstance(data.get("earnings"), dict) else {}
    rows = []
    for key in ["setup_candidates", "analysis_only_candidates", "post_event_watch_candidates"]:
        rows.extend(earnings.get(key) if isinstance(earnings.get(key), list) else [])
    fields = ["event_phase", "liquidity_status", "news_label", "setup_status", "final_action", "reason", "next_step"]
    for row in rows:
        if not isinstance(row, dict):
            continue
        for field in fields:
            value = str(row.get(field) or "")
            if RAW_ENUM_RE.search(value):
                return False
    for group in earnings.get("blocked_groups", []) if isinstance(earnings.get("blocked_groups"), list) else []:
        if RAW_ENUM_RE.search(str(group.get("reason") or "")):
            return False
    return True


def _research_quality_warnings(data: dict[str, Any]) -> list[str]:
    warnings: list[str] = []
    candidates = _research_candidates(data)
    if not candidates:
        return warnings
    unknown_rows = 0
    cache_rows = 0
    sandbox_possible = 0
    for row in candidates:
        freshness = [row.get("quote_freshness"), row.get("news_freshness"), row.get("ohlcv_freshness")]
        if sum(1 for value in freshness if str(value or "").lower() in {"", "unknown", "missing", "unavailable"}) >= 2:
            unknown_rows += 1
        if row.get("is_cache_fallback"):
            cache_rows += 1
        if row.get("execution_readiness") in {"Sandbox Review Possible", "Research Setup Ready"}:
            sandbox_possible += 1
    if unknown_rows / len(candidates) > 0.5:
        warnings.append("Research candidates have incomplete quote/news/OHLCV freshness.")
    if cache_rows / len(candidates) > 0.5:
        warnings.append("Research candidates are cache/latest-artifact heavy.")
    if sandbox_possible == 0:
        warnings.append("Research page has no sandbox-review-possible rows.")
    return warnings


def _check(checks: list[dict[str, Any]], name: str, passed: bool, detail: str = "") -> None:
    checks.append({"name": name, "status": "passed" if bool(passed) else "failed", "detail": detail})


def _write_quality(payload: dict[str, Any], *, html_path: Path) -> None:
    if html_path.name.startswith("qavorel_dashboard_mockup"):
        json_path = QUALITY_JSON
        html_out = QUALITY_HTML
    else:
        json_path = LATEST_DASHBOARD_QUALITY_JSON
        html_out = LATEST_DASHBOARD_QUALITY_HTML
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    rows = "".join(
        "<tr>"
        f"<td>{html.escape(str(item.get('name')))}</td>"
        f"<td>{html.escape(str(item.get('status')))}</td>"
        f"<td>{html.escape(str(item.get('detail') or ''))}</td>"
        "</tr>"
        for item in payload.get("checks", [])
    )
    warnings = "".join(f"<li>{html.escape(str(w))}</li>" for w in payload.get("warnings", []))
    html_out.write_text(
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<title>Qavorel Dashboard Quality</title>"
        "<style>body{font-family:Arial,sans-serif;margin:28px;color:#111827}table{border-collapse:collapse;width:100%}th,td{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left}.failed{color:#b91c1c}.passed{color:#047857}</style>"
        "</head><body>"
        f"<h1>Qavorel Dashboard Quality: <span class='{html.escape(str(payload.get('status')))}'>{html.escape(str(payload.get('status')))}</span></h1>"
        f"<p>HTML: <code>{html.escape(str(payload.get('html_path')))}</code></p>"
        f"<p>Data: <code>{html.escape(str(payload.get('data_path')))}</code></p>"
        f"<h2>Warnings</h2><ul>{warnings or '<li>None</li>'}</ul>"
        f"<table><thead><tr><th>Check</th><th>Status</th><th>Detail</th></tr></thead><tbody>{rows}</tbody></table>"
        "</body></html>",
        encoding="utf-8",
    )


def main() -> None:
    payload = run_dashboard_quality()
    print(json.dumps({"status": payload["status"], "checks": len(payload["checks"]), "warnings": len(payload["warnings"])}, indent=2))


if __name__ == "__main__":
    main()
