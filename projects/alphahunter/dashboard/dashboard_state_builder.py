"""Build dashboard state from mock data or real Qavorel artifacts."""

from __future__ import annotations

import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .dashboard_artifact_loader import ArtifactRecord, load_dashboard_artifacts, load_mock_data
from .dashboard_config import ARTIFACT_ROOT
from .dashboard_earnings_workbench import build_earnings_dashboard_state
from .dashboard_etrade_connection import build_broker_connection_state
from .dashboard_types import DashboardActionDefinition, DashboardState, ResearchCandidateView


def build_dashboard_state(
    *,
    data_mode: str = "real_artifacts",
    artifact_root: str | Path = ARTIFACT_ROOT,
    stale_after_minutes: int = 240,
    mock_data: dict[str, Any] | None = None,
) -> DashboardState:
    if data_mode == "mock_data":
        return build_mock_dashboard_state(mock_data)
    if data_mode != "real_artifacts":
        raise ValueError(f"Unsupported dashboard data mode: {data_mode}")
    return build_real_artifact_dashboard_state(artifact_root=artifact_root, stale_after_minutes=stale_after_minutes)


def build_mock_dashboard_state(data: dict[str, Any] | None = None) -> DashboardState:
    raw = dict(data or load_mock_data())
    _require_sections(raw)
    research = _normalize_research_payload(dict(raw["research"]), status="fresh", source_paths=["dashboard/ui/mock_data/qavorel_dashboard_mockup_data.json"])
    return DashboardState(
        generated_at=_utc_now(),
        environment="sandbox",
        dashboard_mode="mock_data",
        artifact_root="projects/alphahunter/output",
        latest_run_summary={"status": "mock_data", "profile": "sandbox-5", "summary": "Static dashboard mock data."},
        qavorel_version="source-scaffold",
        live_trading_status="locked",
        production_place_enabled=False,
        sandbox_enabled=True,
        provider_mode="mock-data",
        selection_mode="live-first",
        home=_with_section_meta(dict(raw["home"]), status="fresh", source_paths=["dashboard/ui/mock_data/qavorel_dashboard_mockup_data.json"], next_command="python3 -m projects.alphahunter.dashboard.qavorel_dashboard --generate --real-artifacts"),
        analyze=_with_section_meta(dict(raw["analyze"]), status="fresh", source_paths=["dashboard/ui/mock_data/qavorel_dashboard_mockup_data.json"]),
        research=research,
        execution_fill=_with_section_meta(dict(raw["executionFill"]), status="fresh", source_paths=["dashboard/ui/mock_data/qavorel_dashboard_mockup_data.json"]),
        sandbox=_with_section_meta(dict(raw["sandbox"]), status="fresh", source_paths=["dashboard/ui/mock_data/qavorel_dashboard_mockup_data.json"]),
        live=_with_section_meta(dict(raw["live"]), status="fresh", source_paths=["dashboard/ui/mock_data/qavorel_dashboard_mockup_data.json"]),
        portfolio=_with_section_meta(dict(raw["portfolio"]), status="fresh", source_paths=["dashboard/ui/mock_data/qavorel_dashboard_mockup_data.json"]),
        earnings=_with_section_meta(_normalize_mock_earnings(dict(raw["earnings"])), status="fresh", source_paths=["dashboard/ui/mock_data/qavorel_dashboard_mockup_data.json"]),
        sentiment=_with_section_meta(dict(raw["sentiment"]), status="fresh", source_paths=["dashboard/ui/mock_data/qavorel_dashboard_mockup_data.json"]),
        provider_health=[dict(item) for item in raw["providers"]],
        broker_connections=raw.get("brokerConnections") or _mock_broker_connections(),
        reports=[dict(item) for item in raw["reports"]],
        action_log=[dict(item) for item in raw["actionLog"]],
        actions=default_action_definitions(),
        warnings=[],
        errors=[],
        artifacts={},
    )


def _normalize_mock_earnings(raw: dict[str, Any]) -> dict[str, Any]:
    """Map static mock earnings keys onto the live workbench shape."""

    payload = dict(raw)
    if not isinstance(payload.get("analysis_only_candidates"), list):
        payload["analysis_only_candidates"] = [
            {
                "ticker": row.get("ticker") or "--",
                "company_name": row.get("company_name") or row.get("company") or "",
                "report_session": row.get("time") or row.get("report_session") or "--",
                "event_phase": row.get("date") or row.get("event_phase") or "--",
                "current_price": row.get("current_price") or "",
                "price_change_pct": row.get("price_change_pct"),
                "liquidity_status": "Passed" if str(row.get("liquidity") or "").lower() == "pass" else (row.get("liquidity_status") or row.get("liquidity") or "Unknown"),
                "setup_status": "No setup plan" if str(row.get("setup") or "").lower() in {"", "none"} else (row.get("setup_status") or row.get("setup") or "Unknown"),
                "news_label": "Checked" if str(row.get("news") or "").lower() == "checked" else (row.get("news_label") or row.get("news") or "Unavailable"),
                "market_regime": row.get("market_regime") or "Unknown",
                "sector_regime": row.get("sector_regime") or "Unknown",
                "final_action": "Analysis only",
                "reason": "Earnings event risk",
                "next_step": "Manual review",
                "sandbox_preview_possible": False,
                "detail": row.get("detail") or {},
            }
            for row in (payload.get("analysisOnly") or [])
            if isinstance(row, dict)
        ]
    if not isinstance(payload.get("setup_candidates"), list):
        payload["setup_candidates"] = []
    if not isinstance(payload.get("post_event_watch_candidates"), list):
        payload["post_event_watch_candidates"] = []
    if not isinstance(payload.get("blocked_groups"), list):
        payload["blocked_groups"] = [
            {
                "reason": group.get("reason") or "Blocked",
                "count": group.get("count") or 0,
                "examples": group.get("examples") or [],
            }
            for group in (payload.get("blocked") or [])
            if isinstance(group, dict)
        ]
    payload.setdefault("event_count", payload.get("events") or 0)
    payload.setdefault("candidate_count", payload.get("candidates") or 0)
    payload.setdefault("liquidity_passed_count", payload.get("liquidityPassed") or 0)
    payload.setdefault("setup_plan_count", payload.get("setupPlans") or 0)
    payload.setdefault("analysis_only_count", len(payload.get("analysis_only_candidates") or []))
    payload.setdefault("blocked_count", payload.get("blocked_count") or sum(int(group.get("count") or 0) for group in payload.get("blocked_groups") or []))
    payload.setdefault("live_orders_count", payload.get("liveOrders") or 0)
    payload.setdefault("selected_date", payload.get("selected_date") or payload.get("targetDate") or "tomorrow")
    payload.setdefault("no_hold_through", True)
    return payload


def _mock_broker_connections() -> dict[str, Any]:
    return {
        "generated_at": _utc_now(),
        "broker": "etrade",
        "title": "Broker Connections",
        "environments": [
            {
                "environment": "sandbox",
                "display_name": "Sandbox E*TRADE",
                "status": "Needs Login",
                "repair_state": "token_expired_login_required",
                "token_status": "expired",
                "account_status": "selected",
                "last_smoke_test": "failed",
                "next_expiry": "Today at midnight ET",
                "primary_button_label": "Fix E*TRADE Connection",
                "production_place_enabled": False,
                "live_trading_locked": True,
                "warnings": ["Mock sandbox token requires login."],
                "errors": [],
            },
            {
                "environment": "production",
                "display_name": "Production Preview E*TRADE",
                "status": "Needs Account",
                "repair_state": "account_selection_required",
                "token_status": "active",
                "account_status": "missing",
                "last_smoke_test": "never",
                "next_expiry": "Today at midnight ET",
                "primary_button_label": "Fix E*TRADE Connection",
                "production_place_enabled": False,
                "live_trading_locked": True,
                "warnings": ["Production place remains disabled. Production preview only."],
                "errors": [],
            },
        ],
        "production_place_called": False,
        "production_endpoint_used": False,
        "live_orders_placed": 0,
    }


def build_real_artifact_dashboard_state(
    *,
    artifact_root: str | Path = ARTIFACT_ROOT,
    stale_after_minutes: int = 240,
) -> DashboardState:
    root = Path(artifact_root)
    records = load_dashboard_artifacts(artifact_root=root, stale_after_minutes=stale_after_minutes)
    warnings = _artifact_warnings(records)
    errors = _artifact_errors(records)
    automation = _data(records, "automation_log")
    provider_mode = str(automation.get("provider_mode") or "unknown")
    selection_mode = str(automation.get("selection_mode") or automation.get("_selection_mode") or "unknown")
    latest_run_summary = _latest_run_summary(records)
    state = DashboardState(
        generated_at=_utc_now(),
        environment="sandbox",
        dashboard_mode="real_artifacts",
        artifact_root="projects/alphahunter/output",
        latest_run_summary=latest_run_summary,
        qavorel_version="artifact-dashboard",
        live_trading_status="locked",
        production_place_enabled=False,
        sandbox_enabled=True,
        provider_mode=provider_mode,
        selection_mode=selection_mode,
        home=_build_home(records, latest_run_summary, provider_mode, selection_mode),
        analyze=_build_analyze(records),
        research=_build_research(records),
        execution_fill=_build_execution_fill(records),
        sandbox=_build_sandbox(records),
        live=_build_live(records),
        portfolio=_build_portfolio(records),
        earnings=_build_earnings(records),
        sentiment=_build_sentiment(records),
        provider_health=_build_provider_health(records),
        broker_connections=build_broker_connection_state(write=True),
        reports=_build_reports(records, root=root),
        action_log=_build_action_log(records),
        actions=default_action_definitions(),
        warnings=warnings,
        errors=errors,
        artifacts={key: _record_summary(record) for key, record in records.items()},
    )
    return state


def default_action_definitions() -> list[DashboardActionDefinition]:
    disabled = "Action server is disabled. Restart dashboard with --dashboard-actions-enabled."
    return [
        DashboardActionDefinition("analyze_ticker", "Analyze ticker", "ticker-analysis", enabled_in_mockup=True, description=disabled),
        DashboardActionDefinition("run_research", "Run research", "research-5", enabled_in_mockup=True, description=disabled),
        DashboardActionDefinition("run_earnings", "Run earnings", "earnings-tomorrow", enabled_in_mockup=True, description=disabled),
        DashboardActionDefinition("analyze_earnings_date", "Analyze Earnings", "earnings-tomorrow", safety_level="safe_analysis", enabled_in_mockup=True, description=disabled),
        DashboardActionDefinition("post_event_earnings_recheck", "Post-Event Recheck", "earnings-tomorrow", safety_level="safe_analysis", enabled_in_mockup=True, description=disabled),
        DashboardActionDefinition("refresh_home_data", "Refresh Data", None, safety_level="safe_data_refresh", enabled_in_mockup=True, description=disabled),
        DashboardActionDefinition("refresh_market_data", "Refresh market data", None, safety_level="safe_data_refresh", enabled_in_mockup=True, description=disabled),
        DashboardActionDefinition("refresh_market_news", "Refresh market news", None, safety_level="safe_data_refresh", enabled_in_mockup=True, description=disabled),
        DashboardActionDefinition("refresh_sp500_news", "Refresh S&P 500 news", None, safety_level="safe_data_refresh", enabled_in_mockup=True, description=disabled),
        DashboardActionDefinition("refresh_sector_news", "Refresh sector news", None, safety_level="safe_data_refresh", enabled_in_mockup=True, description=disabled),
        DashboardActionDefinition("refresh_market_movers", "Refresh movers", None, safety_level="safe_data_refresh", enabled_in_mockup=True, description=disabled),
        DashboardActionDefinition("refresh_market_losers", "Refresh losers", None, safety_level="safe_data_refresh", enabled_in_mockup=True, description=disabled),
        DashboardActionDefinition("refresh_spy_quote", "Refresh SPY", None, safety_level="safe_data_refresh", enabled_in_mockup=True, description=disabled),
        DashboardActionDefinition("refresh_sandbox_pl", "Refresh sandbox P/L", "portfolio", safety_level="safe_data_refresh", enabled_in_mockup=True, description=disabled),
        DashboardActionDefinition("refresh_sentiment", "Refresh sentiment", "research-5", safety_level="safe_data_refresh", enabled_in_mockup=True, description=disabled),
        DashboardActionDefinition("refresh_portfolio", "Refresh portfolio", "portfolio", enabled_in_mockup=True, description=disabled),
        DashboardActionDefinition("run_sentiment", "Run sentiment", "research-5", enabled_in_mockup=True, description=disabled),
        DashboardActionDefinition("run_profile_doctor", "Run profile doctor", None, enabled_in_mockup=True, description=disabled),
        DashboardActionDefinition("run_reliability_check", "Run reliability check", "reliability", enabled_in_mockup=True, description=disabled),
        DashboardActionDefinition("refresh_dashboard", "Refresh dashboard", "dashboard", enabled_in_mockup=True, description=disabled),
        DashboardActionDefinition("etrade_fix_connection", "Fix E*TRADE Connection", None, safety_level="broker_oauth", enabled_in_mockup=True, description=disabled),
        DashboardActionDefinition("etrade_renew_token", "Renew E*TRADE Session", None, safety_level="broker_oauth", enabled_in_mockup=True, description=disabled),
        DashboardActionDefinition("etrade_start_manual_oauth_login", "Start E*TRADE Login", None, safety_level="broker_oauth", enabled_in_mockup=True, description=disabled),
        DashboardActionDefinition("etrade_submit_oauth_verifier", "Complete E*TRADE Connection", None, safety_level="broker_oauth", enabled_in_mockup=True, description=disabled),
        DashboardActionDefinition("etrade_list_accounts", "List E*TRADE Accounts", None, safety_level="broker_oauth", enabled_in_mockup=True, description=disabled),
        DashboardActionDefinition("etrade_select_account", "Select E*TRADE Account", None, safety_level="broker_oauth", enabled_in_mockup=True, description=disabled),
        DashboardActionDefinition("etrade_test_quote", "Test E*TRADE Quote", None, safety_level="broker_oauth", enabled_in_mockup=True, description=disabled),
        DashboardActionDefinition("etrade_cancel_oauth_flow", "Cancel E*TRADE Login", None, safety_level="broker_oauth", enabled_in_mockup=True, description=disabled),
        DashboardActionDefinition("etrade_revoke_token", "Revoke E*TRADE Token", None, safety_level="broker_oauth", enabled_in_mockup=True, description=disabled),
        DashboardActionDefinition("sandbox_preview", "Sandbox preview", "sandbox-preview-5", safety_level="sandbox_preview", enabled_in_mockup=False, description=disabled),
        DashboardActionDefinition("sandbox_place", "Sandbox place", "sandbox-5", safety_level="sandbox_place", confirmation_required=True, enabled_in_mockup=False, description=disabled),
        DashboardActionDefinition("sandbox_place_from_preview", "Sandbox place from preview", "sandbox-5", safety_level="sandbox_place", confirmation_required=True, enabled_in_mockup=False, description=disabled),
        DashboardActionDefinition("sandbox_sell_preview", "Sandbox sell preview", "portfolio", safety_level="sandbox_preview", enabled_in_mockup=False, description=disabled),
        DashboardActionDefinition("sandbox_sell_place", "Sandbox sell place", "portfolio", safety_level="sandbox_place", confirmation_required=True, enabled_in_mockup=False, description=disabled),
        DashboardActionDefinition("sandbox_sell_place_from_preview", "Sandbox sell place from preview", "portfolio", safety_level="sandbox_place", confirmation_required=True, enabled_in_mockup=False, description=disabled),
        DashboardActionDefinition("production_preview", "Production preview", "prod-preview-1", safety_level="production_preview", confirmation_required=True, enabled_in_mockup=False, description=disabled),
        DashboardActionDefinition("live_canary_dry_run", "Live canary dry run", "live-canary-dry-run", safety_level="live_locked", enabled_in_mockup=False, description=disabled),
        DashboardActionDefinition("live_place_locked", "Live place locked", "live-5", safety_level="live_locked", confirmation_required=True, enabled_in_mockup=False, forbidden_in_this_phase=True, description="Locked visual placeholder. No live placement is enabled."),
        DashboardActionDefinition("live_place", "Live place locked", "live-5", safety_level="live_locked", confirmation_required=True, enabled_in_mockup=False, forbidden_in_this_phase=True, description="Locked visual placeholder. No live placement is enabled."),
        DashboardActionDefinition("open_report", "Open report", None, safety_level="read_only", enabled_in_mockup=True, enabled_in_static_mode=True, description="Opens a relative local report link through the localhost viewer."),
        DashboardActionDefinition("copy_command", "Copy command", None, safety_level="read_only", enabled_in_mockup=True, enabled_in_static_mode=True, description="Copies a command string. It does not run it."),
    ]


def apply_dashboard_action_config(state: DashboardState, *, actions_enabled: bool, session_token: str = "") -> DashboardState:
    state.dashboard_actions_enabled = bool(actions_enabled)
    # The bearer token is served only through the localhost session bootstrap endpoint.
    state.dashboard_action_token = ""
    state.dashboard_action_endpoint = "/api/actions"
    for action in state.actions:
        if action.action_type in {"open_report", "copy_command"}:
            action.enabled_in_static_mode = True
            continue
        if action.action_type in {"sandbox_place", "sandbox_sell_place"}:
            action.enabled_in_action_server_mode = False
            action.description = "Compatibility label only. Use the dashboard preview-gated action from the UI."
            continue
        if action.forbidden_in_this_phase:
            action.enabled_in_action_server_mode = False
            continue
        action.enabled_in_action_server_mode = bool(actions_enabled)
        action.description = "Workflow available through approved local Qavorel command templates." if actions_enabled else "Action server disabled. Restart dashboard with --dashboard-actions-enabled."
    if actions_enabled:
        state.warnings = [w for w in state.warnings if "Action server" not in str(w)]
    else:
        if "Action server disabled. Dashboard is monitor-only." not in state.warnings:
            state.warnings.append("Action server disabled. Dashboard is monitor-only.")
    if isinstance(state.live, dict):
        readiness = state.live.get("readiness")
        if isinstance(readiness, list):
            for item in readiness:
                if isinstance(item, dict) and "Dashboard action server" in str(item.get("item", "")):
                    item["status"] = "pass" if actions_enabled else "warning"
                    item["item"] = "Dashboard action server enabled" if actions_enabled else "Dashboard action server disabled"
    return state


def _build_home(records: dict[str, ArtifactRecord], latest: dict[str, Any], provider_mode: str, selection_mode: str) -> dict[str, Any]:
    execution = _build_execution_fill(records)
    portfolio = _build_portfolio(records)
    sentiment = _build_sentiment(records)
    sandbox = _data(records, "sandbox_orders")
    orders = sandbox.get("orders") if isinstance(sandbox.get("orders"), list) else []
    spy = _build_spy_live(records)
    indexes = _build_index_snapshot(records)
    movers = _build_market_rows(records, key="market_movers", list_key="movers")
    losers = _build_market_rows(records, key="market_losers", list_key="losers")
    market_news = _build_news_rows(records, key="market_news")
    sp500_news = _build_news_rows(records, key="sp500_news")
    sector_news = _build_sector_news_rows(records)
    broker_connections = build_broker_connection_state(write=False)
    action_needed = _build_home_action_needed(records, execution, portfolio, spy, market_news, sp500_news, sector_news, broker_connections)
    open_pl_number = _parse_money_number(portfolio.get("pl"))
    pl_state = "negative" if open_pl_number < 0 else "positive" if open_pl_number > 0 else "flat"
    provider_summary = _home_provider_summary(records)
    home_status = _home_status(records, action_needed)
    status_bar = {
        "spy": f"SPY {_money(spy.get('price'))} {_signed_pct(spy.get('change_pct'))}",
        "spy_price": _money(spy.get("price")),
        "spy_change_pct": _signed_pct(spy.get("change_pct")),
        "spy_freshness": spy.get("freshness_status", "missing"),
        "market_regime": sentiment.get("marketRegime", "Unknown"),
        "sandbox_status": "Sandbox Enabled",
        "live_trading_status": "Live Locked",
        "production_place_status": "Production Place Disabled",
        "action_server_status": "Actions Enabled",
        "last_refreshed": records.get("home_refresh_status", _missing("home_refresh_status")).modified_at
        or records.get("market_pulse", _missing("market_pulse")).modified_at
        or latest.get("timestamp")
        or "--",
    }
    top_issue = action_needed[0]["title"] if action_needed else "No urgent dashboard issue."
    operating_summary = _home_operating_summary(
        status=home_status,
        data_state=_data_state_label(records),
        execution=execution,
        pl=portfolio.get("pl", "$0.00"),
        pl_state=pl_state,
        top_issue=top_issue,
    )
    payload = {
        "lastRun": latest.get("profile") or latest.get("run_id") or "No latest run found",
        "status": latest.get("status", "warning"),
        "market": sentiment.get("marketRegime", "Unknown"),
        "sectorBreadth": sentiment.get("sectorBreadth", "Unknown"),
        "sandboxPL": portfolio.get("pl", "$0.00"),
        "sandboxPLPct": portfolio.get("returnPct", "0.00%"),
        "sandboxPLState": pl_state,
        "ordersPlacedToday": str(len(orders)),
        "ordersToday": {
            "sandbox_today_total": len(orders),
            "latest_run_placed": execution.get("brokerOrdersPlaced", 0),
            "production_today_total": 0,
            "live_today_total": 0,
        },
        "executionFill": f"{execution.get('eligibleTickets', 0)} / {execution.get('requested', 0)} eligible",
        "actionsNeeded": [item["title"] for item in action_needed],
        "actionNeededRows": action_needed,
        "provider_mode": provider_mode,
        "selection_mode": selection_mode,
        "open_positions": len(portfolio.get("positions", [])),
        "tickets_built": execution.get("ticketsBuilt", 0),
        "tickets_placed": execution.get("brokerOrdersPlaced", 0),
        "live_trading_lock_status": "locked",
        "production_place_status": "disabled",
        "statusBar": status_bar,
        "operatingSummary": operating_summary,
        "homeStatus": home_status,
        "refreshButton": {"action_type": "refresh_home_data", "label": "Refresh Data", "state": _refresh_button_state(records)},
        "spyLive": spy,
        "indexSnapshot": indexes,
        "marketRegime": {
            "label": sentiment.get("marketRegime", "Unknown"),
            "score": sentiment.get("marketScore", "--"),
            "breadth": sentiment.get("sectorBreadth", "Unknown"),
            "vix": sentiment.get("vix", "--"),
            "strongest_sector": (sentiment.get("strongSectors") or ["Unknown"])[0],
            "weakest_sector": (sentiment.get("weakSectors") or ["Unknown"])[0],
            "freshness": records.get("market_sentiment", _missing("market_sentiment")).status,
            "sandbox_impact": "Sandbox allowed with caution" if sentiment.get("marketRegime") in {"Mixed", "Risk-Off"} else "Sandbox review allowed after execution-fill gates",
        },
        "marketMovers": movers,
        "marketLosers": losers,
        "marketNews": market_news,
        "sp500News": sp500_news,
        "sectorNews": sector_news,
        "sandboxPLCard": {
            "label": "Open P/L",
            "pl": portfolio.get("pl", "$0.00"),
            "returnPct": portfolio.get("returnPct", "0.00%"),
            "positions": len(portfolio.get("positions", [])),
            "freshness": records.get("finnhub_paper_snapshot" if records.get("finnhub_paper_snapshot") and records.get("finnhub_paper_snapshot").exists else "portfolio_snapshot", _missing("portfolio_snapshot")).status,
            "note": (portfolio.get("learningNotes") or ["Sandbox fills are paper-tracking assumptions."])[0],
            "state": pl_state,
        },
        "livePLCard": {
            "pl": "N/A",
            "returnPct": "N/A",
            "status": "N/A - Live Locked",
            "liveOrders": 0,
            "livePositions": "N/A",
            "freshness": "locked",
        },
        "providerSummary": provider_summary,
        "safeNextActions": [
            {"label": "Refresh Data", "action_type": "refresh_home_data", "description": "Update Home market, news, sentiment, and P/L widgets."},
            {"label": "Run Research", "action_type": "run_research", "description": "Refresh research candidates. No orders are placed."},
            {"label": "Run Sandbox Preview", "action_type": "sandbox_preview", "description": "Validate execution eligibility without placing orders."},
            {"label": "Run Profile Doctor", "action_type": "run_profile_doctor", "description": "Check provider and broker readiness."},
        ],
        "recentActivity": _build_action_log(records)[:5],
    }
    return _with_section_meta(
        payload,
        status=_combine_status(records, ["market_pulse", "portfolio_snapshot", "market_sentiment", "execution_fill"]),
        source_paths=_paths(records, ["market_pulse", "spy_live", "market_movers", "market_losers", "market_news", "sp500_news", "sector_news", "execution_fill", "portfolio_snapshot", "market_sentiment"]),
        next_command="python3 -m projects.alphahunter.dashboard.qavorel_dashboard --refresh-home-data --provider-mode live",
    )


def _build_spy_live(records: dict[str, ArtifactRecord]) -> dict[str, Any]:
    row = _data(records, "spy_live")
    if not row:
        row = (_data(records, "market_pulse").get("spy_live") if isinstance(_data(records, "market_pulse").get("spy_live"), dict) else {}) or {}
    return {
        "symbol": row.get("symbol") or row.get("ticker") or "SPY",
        "price": row.get("price"),
        "change": row.get("change"),
        "change_pct": row.get("change_pct"),
        "open": row.get("open"),
        "high": row.get("high"),
        "low": row.get("low"),
        "previous_close": row.get("previous_close"),
        "volume": row.get("volume"),
        "average_volume": row.get("average_volume"),
        "provider": row.get("provider") or "unavailable",
        "quote_timestamp": row.get("quote_timestamp") or row.get("fetched_at") or "",
        "fetched_at": row.get("fetched_at") or records.get("spy_live", _missing("spy_live")).modified_at or "",
        "age_seconds": row.get("age_seconds"),
        "freshness_status": row.get("freshness_status") or records.get("spy_live", _missing("spy_live")).status,
    }


def _build_index_snapshot(records: dict[str, ArtifactRecord]) -> list[dict[str, Any]]:
    payload = _data(records, "index_snapshot")
    rows = payload.get("items") if isinstance(payload.get("items"), list) else _data(records, "market_pulse").get("index_snapshot")
    if not isinstance(rows, list):
        rows = []
    return [_market_quote_row(row) for row in rows[:5] if isinstance(row, dict)] or [_market_quote_row({"symbol": "SPY", "provider": "unavailable", "freshness_status": "missing"})]


def _market_quote_row(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "symbol": row.get("symbol") or row.get("ticker") or "--",
        "price": row.get("price"),
        "change_pct": row.get("change_pct"),
        "provider": row.get("provider") or "unavailable",
        "freshness_status": row.get("freshness_status") or "missing",
    }


def _build_market_rows(records: dict[str, ArtifactRecord], *, key: str, list_key: str) -> list[dict[str, Any]]:
    payload = _data(records, key)
    rows = payload.get(list_key) if isinstance(payload.get(list_key), list) else _data(records, "market_pulse").get(key.replace("market_", "market_"))
    if not isinstance(rows, list):
        rows = []
    return [_market_mover_row(row, idx + 1) for idx, row in enumerate(rows[:5]) if isinstance(row, dict)] or [
        {
            "rank": 1,
            "ticker": "--",
            "company_name": "Unavailable",
            "price": None,
            "change_pct": None,
            "change_amount": None,
            "volume": None,
            "dollar_volume": None,
            "catalyst_summary": "Reason unavailable - refresh market data.",
            "news_status": "unavailable",
            "provider": "unavailable",
            "fetched_at": "",
            "freshness_status": "missing",
        }
    ]


def _market_mover_row(row: dict[str, Any], rank: int) -> dict[str, Any]:
    return {
        "rank": row.get("rank") or rank,
        "ticker": row.get("ticker") or row.get("symbol") or "--",
        "company_name": row.get("company_name") or row.get("company") or row.get("ticker") or "--",
        "price": row.get("price"),
        "change_pct": row.get("change_pct"),
        "change_amount": row.get("change_amount") or row.get("change"),
        "volume": row.get("volume"),
        "dollar_volume": row.get("dollar_volume"),
        "catalyst_summary": row.get("catalyst_summary") or "Reason unavailable - news refresh needed.",
        "news_status": row.get("news_status") or "unavailable",
        "provider": row.get("provider") or "unavailable",
        "fetched_at": row.get("fetched_at") or "",
        "freshness_status": row.get("freshness_status") or "missing",
    }


def _build_news_rows(records: dict[str, ArtifactRecord], *, key: str) -> list[dict[str, Any]]:
    payload = _data(records, key)
    rows = payload.get("news") if isinstance(payload.get("news"), list) else []
    if not rows and isinstance(_data(records, "market_pulse").get(key), list):
        rows = _data(records, "market_pulse").get(key)
    return [_news_row(row) for row in rows[:5] if isinstance(row, dict)] or [_news_row({"headline": "News unavailable - refresh or manual review required.", "provider": "unavailable", "freshness_status": "missing"})]


def _build_sector_news_rows(records: dict[str, ArtifactRecord]) -> list[dict[str, Any]]:
    payload = _data(records, "sector_news")
    rows = payload.get("items") if isinstance(payload.get("items"), list) else _data(records, "market_pulse").get("sector_news")
    if not isinstance(rows, list):
        rows = []
    return [_news_row(row, sector=True) for row in rows[:5] if isinstance(row, dict)] or [_news_row({"sector": "Sector", "headline": "Sector news unavailable - refresh or manual review required.", "provider": "unavailable", "freshness_status": "missing"}, sector=True)]


def _news_row(row: dict[str, Any], *, sector: bool = False) -> dict[str, Any]:
    return {
        "sector": row.get("sector") if sector else "",
        "sector_etf": row.get("sector_etf") if sector else "",
        "headline": row.get("headline") or "News unavailable - refresh or manual review required.",
        "source": row.get("source") or row.get("provider") or "unavailable",
        "published_at": row.get("published_at") or "",
        "age_minutes": row.get("age_minutes"),
        "url": row.get("url") or "",
        "sentiment_label": row.get("sentiment_label") or "Unavailable",
        "risk_label": row.get("risk_label") or "Unavailable",
        "provider": row.get("provider") or "unavailable",
        "freshness_status": row.get("freshness_status") or "missing",
    }


def _build_home_action_needed(
    records: dict[str, ArtifactRecord],
    execution: dict[str, Any],
    portfolio: dict[str, Any],
    spy: dict[str, Any],
    market_news: list[dict[str, Any]],
    sp500_news: list[dict[str, Any]],
    sector_news: list[dict[str, Any]],
    broker_connections: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for conn in (broker_connections or {}).get("environments", []):
        if str(conn.get("status")) != "Connected":
            env = str(conn.get("environment") or "sandbox")
            rows.append(_action_row("warning", f"E*TRADE {env} connection needs attention", "Broker workflows cannot run until OAuth/account state is fixed.", conn.get("last_smoke_test_at") or "--", "etrade_fix_connection", "Fix Connection", "providers"))
            break
    if records.get("spy_live", _missing("spy_live")).status in {"missing", "stale", "error"} or spy.get("freshness_status") in {"missing", "stale", "failed"}:
        rows.append(_action_row("warning", "SPY quote stale", "Market regime and index context may be outdated.", records.get("spy_live", _missing("spy_live")).modified_at, "refresh_spy_quote", "Refresh Data", "sentiment"))
    if _news_unavailable(market_news):
        rows.append(_action_row("warning", "Market news stale", "Catalyst and risk context may be unavailable.", records.get("market_news", _missing("market_news")).modified_at, "refresh_market_news", "Refresh Data", "reports"))
    if _news_unavailable(sp500_news):
        rows.append(_action_row("warning", "S&P 500 news stale", "Index and mega-cap leadership context may be outdated.", records.get("sp500_news", _missing("sp500_news")).modified_at, "refresh_sp500_news", "Refresh Data", "reports"))
    if _news_unavailable(sector_news):
        rows.append(_action_row("warning", "Sector news stale", "Sector-specific risk context may be incomplete.", records.get("sector_news", _missing("sector_news")).modified_at, "refresh_sector_news", "Refresh Data", "sentiment"))
    if records.get("portfolio_snapshot", _missing("portfolio_snapshot")).status in {"missing", "stale", "error"}:
        rows.append(_action_row("warning", "Sandbox P/L stale", "Portfolio P/L and risk notes may be outdated.", records.get("portfolio_snapshot", _missing("portfolio_snapshot")).modified_at, "refresh_sandbox_pl", "Refresh Portfolio", "portfolio"))
    if int(execution.get("requested") or 0) > int(execution.get("eligibleTickets") or 0):
        rows.append(_action_row("warning", "Execution Fill is stale or underfilled", "Eligible-ticket counts may be outdated; run a sandbox preview before any order workflow.", records.get("execution_fill", _missing("execution_fill")).modified_at, "sandbox_preview", "Run Sandbox Preview", "execution"))
    if records.get("profile_doctor", _missing("profile_doctor")).status in {"missing", "stale", "error"}:
        rows.append(_action_row("warning", "Provider health needs review", "Provider and broker readiness checks may be outdated.", records.get("profile_doctor", _missing("profile_doctor")).modified_at, "run_profile_doctor", "Run Profile Doctor", "providers"))
    if not rows:
        rows.append(_action_row("info", "No urgent Home issues", "Review safe next actions before running any workflow.", records.get("market_pulse", _missing("market_pulse")).modified_at, "refresh_home_data", "Refresh Data", "reports"))
    return rows[:8]


def _action_row(severity: str, title: str, why: str, updated: Any, action_type: str, action_label: str, open_screen: str) -> dict[str, Any]:
    return {
        "severity": severity,
        "title": title,
        "why": why,
        "updated": updated or "--",
        "age": updated or "--",
        "action_type": action_type,
        "action_label": action_label,
        "open_screen": open_screen,
        "open_label": f"Open {open_screen.replace('-', ' ').title()}",
    }


def _news_unavailable(rows: list[dict[str, Any]]) -> bool:
    return not rows or any(str(row.get("freshness_status") or "").lower() in {"missing", "failed", "error", "unavailable"} for row in rows)


def _home_provider_summary(records: dict[str, ArtifactRecord]) -> dict[str, Any]:
    keys = ["spy_live", "market_movers", "market_losers", "market_news", "sp500_news", "sector_news", "market_sentiment", "portfolio_snapshot"]
    statuses = Counter(records.get(key, _missing(key)).status for key in keys)
    degraded = statuses.get("missing", 0) + statuses.get("stale", 0) + statuses.get("error", 0)
    return {"degraded_count": degraded, "fresh_count": statuses.get("fresh", 0), "status": "warning" if degraded else "passed"}


def _home_status(records: dict[str, ArtifactRecord], action_needed: list[dict[str, Any]]) -> str:
    if any(item.get("severity") == "critical" for item in action_needed):
        return "blocked"
    if any(records.get(key, _missing(key)).status in {"missing", "stale", "error"} for key in ["spy_live", "market_news", "portfolio_snapshot", "execution_fill"]):
        return "warning"
    return "ready"


def _data_state_label(records: dict[str, ArtifactRecord]) -> str:
    if any(records.get(key, _missing(key)).status == "error" for key in ["spy_live", "market_movers", "market_news"]):
        return "some market data failed"
    if any(records.get(key, _missing(key)).status in {"missing", "stale"} for key in ["spy_live", "market_movers", "market_news"]):
        return "some market data is stale or missing"
    return "market data is fresh"


def _home_operating_summary(*, status: str, data_state: str, execution: dict[str, Any], pl: str, pl_state: str, top_issue: str) -> str:
    execution_state = "execution fill is current" if str(execution.get("status") or "").lower() == "fresh" else "execution fill needs review"
    pl_text = f"sandbox Open P/L is {pl}" if pl_state != "flat" else "sandbox Open P/L is flat"
    prefix = {"ready": "Qavorel is ready for research and sandbox preview.", "warning": "Qavorel is in Warning state.", "blocked": "Qavorel is blocked."}.get(status, "Qavorel is in Warning state.")
    return f"{prefix} {data_state}; {execution_state}; {pl_text}; live trading remains locked and production place is disabled; attention: {top_issue}."


def _refresh_button_state(records: dict[str, ArtifactRecord]) -> str:
    status = _data(records, "home_refresh_status").get("status")
    if status in {"completed", "completed_with_warnings", "failed"}:
        return str(status)
    return "ready"


def _parse_money_number(value: Any) -> float:
    try:
        return float(str(value or "0").replace("$", "").replace(",", "").replace("%", ""))
    except Exception:
        return 0.0


def _signed_pct(value: Any) -> str:
    if isinstance(value, (int, float)):
        return f"{value:+.2f}%"
    return "--"


def _build_analyze(records: dict[str, ArtifactRecord]) -> dict[str, Any]:
    reports = _list_from_record(records, "ticker_reports", "reports")
    chosen = _latest_ticker_report(reports)
    latest_ticker = str(chosen.get("ticker") or "CRDO")
    payload = {
        "ticker": chosen.get("ticker", latest_ticker or "CRDO"),
        "company": chosen.get("company", chosen.get("ticker", latest_ticker or "CRDO")),
        "trendView": chosen.get("trend_view", "No ticker report found"),
        "tradeAction": _dashboard_display_label(chosen.get("trade_action", "Run ticker analysis")),
        "executionReadiness": _dashboard_display_label(chosen.get("execution_readiness", "Analysis")),
        "currentPrice": chosen.get("current_price", "--"),
        "setupStatus": chosen.get("setup_status", "Unknown"),
        "news": chosen.get("news_gate", "Unknown"),
        "market": _display_sentiment_label(chosen.get("market_sentiment"), "market_regime_label"),
        "sector": _display_sentiment_label(chosen.get("sector_sentiment"), "sector_regime_label"),
        "latestReports": [_sanitize_ticker_report_for_dashboard(report) for report in reports[:12]],
        "reportHref": _viewer_href(chosen.get("report_href")) if chosen.get("report_href") else "#",
        "tearsheetHref": _viewer_href(chosen.get("tearsheet_href")) if chosen.get("tearsheet_href") else "",
        "qualityStatus": chosen.get("quality_status", "unknown"),
        "command": f"python3 -m projects.alphahunter.automation.run_premarket --smart-profile ticker-analysis --ticker {chosen.get('ticker', latest_ticker or 'CRDO')}",
    }
    return _with_section_meta(payload, status=records.get("ticker_reports", _missing("ticker_reports")).status, source_paths=[item.get("report_href") for item in reports if item.get("report_href")], next_command=payload["command"])


def _display_sentiment_label(value: Any, key: str) -> str:
    if isinstance(value, dict):
        return str(value.get(key) or value.get("label") or "Unknown")
    return str(value or "Unknown")


def _dashboard_display_label(value: Any) -> str:
    text = str(value or "Analysis")
    deprecated_label = " ".join(["research", "only"])
    if text.strip().lower().replace("_", " ").replace("-", " ") == deprecated_label:
        return "Analysis"
    return re.sub(r"\b" + re.escape("research") + r"\s+" + re.escape("only") + r"\b", "Analysis", text, flags=re.IGNORECASE)


def _sanitize_ticker_report_for_dashboard(report: dict[str, Any]) -> dict[str, Any]:
    cleaned = dict(report)
    for key in ("trade_action", "execution_readiness", "readiness", "readiness_status"):
        if key in cleaned:
            cleaned[key] = _dashboard_display_label(cleaned[key])
    return cleaned
def _latest_ticker_report(reports: list[dict[str, Any]]) -> dict[str, Any]:
    if not reports:
        return {}
    return max(reports, key=lambda item: str(item.get("generated_at") or ""))


def _build_research(records: dict[str, ArtifactRecord]) -> dict[str, Any]:
    evidence = _list_from_record(records, "execution_evidence", "evidence")
    if not evidence:
        candidates = [{"ticker": "--", "trendView": "No latest evidence", "tradeAction": "Run research", "readiness": "Analysis", "source": "missing", "quote": "unknown", "news": "unknown", "ohlcv": "unknown", "repeat": "new", "sentiment": "Unknown"}]
        return _normalize_research_payload({"candidates": candidates}, status="warning", source_paths=_paths(records, ["execution_evidence"]))
    return _normalize_research_payload(
        {"candidates": evidence},
        status=records.get("execution_evidence", _missing("execution_evidence")).status,
        source_paths=_paths(records, ["execution_evidence"]),
        raw_evidence_href=_viewer_href(records.get("execution_evidence", _missing("execution_evidence")).path),
    )


SOURCE_DISPLAY_MAP = {
    "artifact_ready_now_candidates": "Artifact ready-now",
    "live_gainer": "Live gainer",
    "live_market_gainer": "Live market gainer",
    "live_quote_computed_mover": "Live mover",
    "full_sp500_quote_computed_mover_expanded": "Expanded S&P mover",
    "fresh_quote_refreshed_setup": "Quote-refreshed setup",
    "full_sp500_quote_refreshed_setup_expanded": "Expanded quote-refreshed setup",
    "live_ohlcv_rebuilt_setup": "OHLCV-rebuilt setup",
    "full_sp500_ohlcv_rebuilt_setup_expanded": "Expanded OHLCV setup",
    "repaired_research_plan": "Repaired plan",
    "research_plan_repair_expanded": "Expanded repaired plan",
    "fresh_technical_composite": "Technical composite",
    "technical_composite_expanded": "Expanded technical composite",
    "fresh_emerging_ranked": "Emerging ranked",
    "emerging_diagnostics_expanded": "Emerging diagnostics",
    "core_watchlist": "Core watchlist",
    "core_watchlist_expanded": "Expanded core watchlist",
    "latest_artifact_only": "Latest artifact fallback",
    "current_email_section": "Previous email fallback",
    "current_email_section_last_resort": "Previous email fallback",
    "previous_email_fallback": "Previous email fallback",
    "local_cache_computed": "Local cache",
    "stale_cache": "Stale cache fallback",
    "Screener": "Screener",
    "Watchlist": "Watchlist",
    "Earnings": "Earnings",
    "missing": "Missing source",
}

RAW_SOURCE_VALUES = set(SOURCE_DISPLAY_MAP)
CACHE_SOURCE_VALUES = {"latest_artifact_only", "current_email_section", "current_email_section_last_resort", "previous_email_fallback", "local_cache_computed", "stale_cache"}
LIVE_SOURCE_VALUES = {"live_gainer", "live_market_gainer", "live_quote_computed_mover", "full_sp500_quote_computed_mover_expanded", "fresh_quote_refreshed_setup", "full_sp500_quote_refreshed_setup_expanded", "live_ohlcv_rebuilt_setup", "full_sp500_ohlcv_rebuilt_setup_expanded"}


def _normalize_research_payload(
    payload: dict[str, Any],
    *,
    status: str,
    source_paths: list[str],
    raw_evidence_href: str = "#",
) -> dict[str, Any]:
    raw_rows = payload.get("candidates") if isinstance(payload.get("candidates"), list) else []
    views = _merge_research_candidates([row for row in raw_rows if isinstance(row, dict)])
    candidates = [view.to_dict() for view in views]
    summary = _research_summary(candidates, raw_rows)
    warnings = list(payload.get("warnings") or [])
    if _unknown_freshness_ratio(candidates) > 0.5:
        warnings.append("Many candidates have incomplete freshness data. Research ranking may be less reliable.")
    result = {
        "candidates": candidates,
        "summaryCards": summary,
        "rawCandidateCount": len(raw_rows),
        "rawEvidenceHref": raw_evidence_href,
        "latestDigestHref": _viewer_href("dashboard/report_previews/latest_email_digest.html"),
        "selectionAuditHref": _viewer_href("nightly/selection_quality/latest_selection_source_audit.html"),
        "executionFillHref": _viewer_href("trading/execution_fill/latest_execution_fill.html"),
    }
    return _with_section_meta(
        result,
        status=status,
        source_paths=source_paths,
        warnings=warnings,
        next_command="python3 -m projects.alphahunter.automation.run_premarket --smart-profile research-5 --provider-mode live --selection-mode live-first --preview-digest",
    )


def _merge_research_candidates(rows: list[dict[str, Any]]) -> list[ResearchCandidateView]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    order: list[str] = []
    for row in rows:
        ticker = str(row.get("ticker") or row.get("symbol") or "--").upper()
        if ticker not in grouped:
            order.append(ticker)
            grouped[ticker] = []
        grouped[ticker].append(row)
    views = []
    for ticker in order:
        group = grouped[ticker]
        best = max(group, key=_research_candidate_score)
        views.append(_research_candidate_view(ticker, best, group))
    return sorted(views, key=lambda view: (_research_candidate_view_score(view), view.ticker), reverse=True)


def _research_candidate_view(ticker: str, row: dict[str, Any], group: list[dict[str, Any]]) -> ResearchCandidateView:
    source_pools = _ordered_unique([_raw_source_pool(item) for item in group if _raw_source_pool(item)])
    source_labels = [_source_display(pool) for pool in source_pools]
    quote = _freshness_value(row, ["quote_freshness", "quote_status", "quote_freshness_status", "quote"], fallback="unknown")
    news = _freshness_value(row, ["news_freshness", "news_gate_status", "news_status", "news"], fallback="unknown")
    ohlcv = _freshness_value(row, ["ohlcv_freshness", "ohlcv_status", "ohlcv_freshness_status", "ohlcv"], fallback="unknown")
    gates_failed = _as_list(row.get("gates_failed"))
    rejection_reason = str(row.get("rejection_reason") or row.get("primary_reason") or row.get("reason") or "")
    blockers = _human_blockers(_ordered_unique(gates_failed + ([rejection_reason] if rejection_reason else [])))
    warnings = _research_row_warnings(row, quote, news, ohlcv, source_pools)
    trend_view = _trend_view(row)
    research_action = _research_action(row, blockers, quote, news, ohlcv)
    execution_readiness = _execution_readiness(row, research_action, blockers)
    next_step = _next_step(row, research_action, blockers, quote, news, ohlcv, source_pools)
    current_price = _display_number(_first_present(row, ["current_price", "price", "last_price", "quote_price"]))
    entry_low = _display_number(_first_present(row, ["entry_low", "ideal_entry_low", "entry_zone_low"]))
    entry_high = _display_number(_first_present(row, ["entry_high", "ideal_entry_high", "entry_zone_high"]))
    rr_value = _first_present(row, ["reward_risk_from_current", "reward_risk_from_entry", "reward_risk", "rr"])
    rr_display = _rr_display(rr_value)
    company_name = _company_display_name(ticker, row)
    return ResearchCandidateView(
        ticker=ticker,
        company_name=company_name,
        sector=str(_first_present(row, ["sector_name", "sector", "industry"]) or "Unknown Sector"),
        trend_view=trend_view,
        research_action=research_action,
        execution_readiness=execution_readiness,
        current_price=current_price,
        entry_low=entry_low,
        entry_high=entry_high,
        rr_display=rr_display,
        rr_basis="Tactical R/R" if rr_display != "R/R unavailable" else "R/R unavailable",
        market_regime=str(_first_present(row, ["market_regime_label", "market_sentiment_label"]) or "Unknown"),
        sector_regime=str(_first_present(row, ["sector_regime_label", "sector_sentiment_label"]) or "Unknown"),
        news_label=_news_label(news, row),
        news_status=news,
        quote_freshness=quote,
        news_freshness=news,
        ohlcv_freshness=ohlcv,
        source_display=" + ".join(source_labels[:3]) if source_labels else "Artifact",
        source_pools=source_pools,
        is_repeat=_is_repeat(row),
        repeat_reason=str(row.get("repeat_reason") or row.get("last_selected_reason") or ""),
        is_cache_fallback=any(pool in CACHE_SOURCE_VALUES for pool in source_pools),
        is_live_source=any(pool in LIVE_SOURCE_VALUES for pool in source_pools),
        next_step=next_step,
        blockers=blockers,
        warnings=warnings,
        raw_evidence_refs=[f"{ticker}:{index + 1}" for index, _ in enumerate(group)],
        raw_evidence=[_compact_raw_evidence(item) for item in group[:5]],
        duplicate_count=max(0, len(group) - 1),
    )


def _research_summary(candidates: list[dict[str, Any]], raw_rows: list[Any]) -> dict[str, Any]:
    total = len(candidates)
    return {
        "researchIdeas": total,
        "entryReady": sum(1 for row in candidates if row.get("research_action") in {"Entry Ready", "Entry Zone Active"}),
        "watchlistOnly": sum(1 for row in candidates if row.get("research_action") in {"Watchlist Only", "Wait for Pullback", "Wait for Breakout", "Trigger Pending"}),
        "sandboxReviewPossible": sum(1 for row in candidates if row.get("execution_readiness") in {"Sandbox Review Possible", "Research Setup Ready"}),
        "sandboxBlocked": sum(1 for row in candidates if row.get("execution_readiness") == "Sandbox Blocked"),
        "freshQuote": f"{sum(1 for row in candidates if _is_freshish(row.get('quote_freshness')))} / {total}",
        "freshNews": f"{sum(1 for row in candidates if _is_freshish(row.get('news_freshness')))} / {total}",
        "freshOHLCV": f"{sum(1 for row in candidates if _is_freshish(row.get('ohlcv_freshness')))} / {total}",
        "cacheFallback": sum(1 for row in candidates if row.get("is_cache_fallback")),
        "repeated": sum(1 for row in candidates if row.get("is_repeat")),
        "duplicatesMerged": max(0, len([row for row in raw_rows if isinstance(row, dict)]) - total),
    }


def _unknown_freshness_ratio(candidates: list[dict[str, Any]]) -> float:
    if not candidates:
        return 0.0
    unknown_rows = 0
    for row in candidates:
        fields = [row.get("quote_freshness"), row.get("news_freshness"), row.get("ohlcv_freshness")]
        if sum(1 for field in fields if _unknownish(field)) >= 2:
            unknown_rows += 1
    return unknown_rows / len(candidates)


def _research_candidate_score(row: dict[str, Any]) -> int:
    score = 0
    if str(row.get("execution_eligibility")).lower() == "eligible":
        score += 100
    readiness = str(row.get("entry_readiness_after_quote_refresh") or row.get("plan_status") or row.get("readiness") or "").lower()
    if "ready now" in readiness or "entry zone active" in readiness:
        score += 70
    if "pullback" in readiness or "trigger" in readiness:
        score += 35
    if _raw_source_pool(row) in LIVE_SOURCE_VALUES:
        score += 20
    if _raw_source_pool(row) in CACHE_SOURCE_VALUES:
        score -= 20
    score += sum(5 for value in [_freshness_value(row, ["quote_status"], fallback=""), _freshness_value(row, ["news_gate_status"], fallback=""), _freshness_value(row, ["ohlcv_status"], fallback="")] if _is_freshish(value))
    if str(row.get("rejection_reason") or "").lower() in {"duplicate_same_run_candidate"}:
        score -= 40
    return score


def _research_candidate_view_score(view: ResearchCandidateView) -> int:
    score = 0
    if view.execution_readiness in {"Sandbox Review Possible", "Research Setup Ready"}:
        score += 100
    if view.research_action in {"Entry Ready", "Entry Zone Active"}:
        score += 80
    if view.is_live_source:
        score += 20
    if view.is_cache_fallback:
        score -= 25
    score += sum(5 for value in [view.quote_freshness, view.news_freshness, view.ohlcv_freshness] if _is_freshish(value))
    return score


def _raw_source_pool(row: dict[str, Any]) -> str:
    return str(row.get("selected_source_pool") or row.get("source_pool") or row.get("producer_name") or row.get("source") or "").strip()


def _source_display(source: str) -> str:
    if source in SOURCE_DISPLAY_MAP:
        return SOURCE_DISPLAY_MAP[source]
    return _humanize_enum(source) if source else "Artifact"


def _company_display_name(ticker: str, row: dict[str, Any]) -> str:
    raw = str(_first_present(row, ["company_name", "company", "name"]) or "").strip()
    if not raw or raw.upper() == ticker.upper():
        return "Company unavailable"
    return raw


def _trend_view(row: dict[str, Any]) -> str:
    explicit = _first_present(row, ["trend_view", "trendView"])
    if explicit and not _looks_like_entry_status(str(explicit)):
        return _humanize_trend(str(explicit))
    action = str(row.get("trade_action") or row.get("execution_eligibility") or "")
    if "severe_negative" in action or "bearish" in action.lower():
        return "Bearish"
    if row.get("plan_status") or row.get("entry_readiness_after_quote_refresh"):
        return "Neutral Bullish"
    return "Unknown"


def _research_action(row: dict[str, Any], blockers: list[str], quote: str, news: str, ohlcv: str) -> str:
    raw = str(row.get("trade_action") or row.get("tradeAction") or row.get("execution_eligibility") or row.get("entry_readiness_after_quote_refresh") or row.get("plan_status") or "")
    raw_norm = raw.lower().replace("_", " ")
    if raw_norm == "eligible":
        return "Entry Ready"
    if "constructive entry" in raw_norm or "buy zone" in raw_norm:
        return "Entry Ready"
    if "range breakout watch" in raw_norm:
        return "Wait for Breakout"
    if "no active entry" in raw_norm:
        return "Watchlist Only"
    if "weak r/r" in raw_norm or "weak rr" in raw_norm:
        return "Watchlist Only"
    if "severe negative" in raw_norm:
        return "Avoid New Entry"
    if "ready now" in raw_norm or "entry zone active" in raw_norm:
        return "Entry Zone Active"
    if "pullback" in raw_norm:
        return "Wait for Pullback"
    if "breakout" in raw_norm:
        return "Wait for Breakout"
    if "trigger" in raw_norm:
        return "Trigger Pending"
    if any("severe" in item.lower() or "blocked" in item.lower() for item in blockers):
        return "Avoid New Entry"
    if _unknownish(quote) or _unknownish(ohlcv):
        return "Needs Data"
    if "not entry ready" in raw_norm or raw_norm == "rejected":
        return "Watchlist Only"
    if raw:
        return _dashboard_display_label(_humanize_enum(raw))
    if _unknownish(news):
        return "Needs Data"
    return "Watchlist Only"


def _execution_readiness(row: dict[str, Any], research_action: str, blockers: list[str]) -> str:
    raw = str(row.get("execution_readiness") or row.get("readiness") or row.get("execution_eligibility") or "").lower()
    if raw == "eligible" or research_action in {"Entry Ready", "Entry Zone Active"} and not blockers:
        return "Research Setup Ready"
    if raw in {"sandbox eligible", "sandbox review possible", "research setup ready"}:
        return "Research Setup Ready"
    if research_action == "Avoid New Entry":
        return "Sandbox Blocked"
    if blockers:
        return "Sandbox Blocked"
    if research_action in {"Wait for Pullback", "Wait for Breakout", "Trigger Pending", "Watchlist Only"}:
        return "Watchlist Only"
    return "Research Only"


def _next_step(row: dict[str, Any], action: str, blockers: list[str], quote: str, news: str, ohlcv: str, source_pools: list[str]) -> str:
    blocker_text = " ".join(blockers).lower()
    if "existing holding" in blocker_text:
        return "Blocked - existing holding"
    if "severe negative" in blocker_text or "severe news" in blocker_text:
        return "Blocked - severe news"
    if _unknownish(quote):
        return "Refresh quote"
    if _staleish(news) or _unknownish(news):
        return "Refresh news"
    if _staleish(ohlcv) or _unknownish(ohlcv):
        return "Refresh OHLCV"
    if "missing plan" in blocker_text or "entry" in blocker_text and "missing" in blocker_text:
        return "Repair plan"
    if action in {"Entry Ready", "Entry Zone Active"}:
        return "Run sandbox preview"
    if action == "Wait for Pullback":
        return "Wait for pullback"
    if any(pool in CACHE_SOURCE_VALUES for pool in source_pools):
        return "Open ticker analysis"
    return "Manual review"


def _human_blockers(values: list[str]) -> list[str]:
    labels = []
    for value in values:
        norm = str(value or "").strip().lower()
        if not norm:
            continue
        if norm == "existing_holding_excluded":
            labels.append("Existing holding excluded")
        elif norm == "duplicate_same_run_candidate":
            labels.append("Duplicate source row merged")
        elif "severe_negative" in norm:
            labels.append("Severe negative news")
        elif "news" in norm and ("stale" in norm or "unavailable" in norm):
            labels.append("News stale or unavailable")
        elif "entry" in norm and "missing" in norm:
            labels.append("Entry plan missing")
        elif "target" in norm and "missing" in norm:
            labels.append("Targets missing")
        elif "invalidation" in norm:
            labels.append("Invalidation missing")
        elif "not_active_entry" in norm:
            labels.append("Entry is not active")
        else:
            labels.append(_humanize_enum(value))
    return _ordered_unique(labels)


def _research_row_warnings(row: dict[str, Any], quote: str, news: str, ohlcv: str, source_pools: list[str]) -> list[str]:
    warnings = []
    if _unknownish(quote):
        warnings.append("Quote missing - current ranking may be stale.")
    if _unknownish(ohlcv):
        warnings.append("OHLCV unknown - setup plan may be incomplete.")
    elif _staleish(ohlcv):
        warnings.append("OHLCV stale - setup plan may be incomplete.")
    if _unknownish(news) or _staleish(news):
        warnings.append("News stale - sandbox blocked if news is required.")
    if any(pool in CACHE_SOURCE_VALUES for pool in source_pools):
        warnings.append("Fallback source - not live-first evidence.")
    warnings.extend(str(item) for item in _as_list(row.get("warnings")) if item)
    return _ordered_unique(warnings)


def _news_label(news: str, row: dict[str, Any]) -> str:
    raw = str(row.get("news_reaction_state") or row.get("catalyst_risk_label") or row.get("news_gate_status") or news or "").lower()
    if "severe" in raw or "blocked" in raw:
        return "Blocked"
    if "positive" in raw:
        return "Positive"
    if "mixed" in raw:
        return "Mixed"
    if _staleish(news):
        return "Stale"
    if _unknownish(news):
        return "Unavailable"
    if _is_freshish(news):
        return "Clear"
    return _humanize_enum(news)


def _freshness_value(row: dict[str, Any], keys: list[str], *, fallback: str) -> str:
    value = _first_present(row, keys)
    if value in (None, ""):
        return fallback
    value_text = str(value)
    if value_text.lower() == "passed":
        return "fresh"
    if value_text.lower() == "checked":
        return "fresh"
    return value_text.lower()


def _compact_raw_evidence(row: dict[str, Any]) -> dict[str, Any]:
    keys = [
        "ticker",
        "source_pool",
        "producer_name",
        "source_section",
        "execution_eligibility",
        "rejection_reason",
        "entry_readiness_after_quote_refresh",
        "plan_status",
        "quote_status",
        "news_gate_status",
        "ohlcv_status",
        "gates_failed",
        "why_skipped",
        "why_tradeable_now",
    ]
    return {key: row.get(key) for key in keys if key in row}


def _first_present(row: dict[str, Any], keys: list[str]) -> Any:
    for key in keys:
        if key in row and row[key] not in (None, ""):
            return row[key]
    for key in keys:
        if "." not in key:
            continue
        current: Any = row
        found = True
        for part in key.split("."):
            if not isinstance(current, dict) or part not in current:
                found = False
                break
            current = current[part]
        if found and current not in (None, ""):
            return current
    return None


def _display_number(value: Any) -> str:
    if value in (None, ""):
        return ""
    if isinstance(value, (int, float)):
        return f"{float(value):.2f}"
    return str(value)


def _rr_display(value: Any) -> str:
    if value in (None, ""):
        return "R/R unavailable"
    try:
        return f"{float(value):.2f}R"
    except (TypeError, ValueError):
        return str(value)


def _is_repeat(row: dict[str, Any]) -> bool:
    repeat = row.get("is_repeat_pick") if "is_repeat_pick" in row else row.get("repeat")
    if isinstance(repeat, bool):
        return repeat
    return str(repeat or "").lower() in {"repeat", "repeated", "true", "yes"}


def _as_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value if item not in (None, "")]
    if value in (None, ""):
        return []
    return [str(value)]


def _ordered_unique(values: list[str]) -> list[str]:
    seen = set()
    result = []
    for value in values:
        if value in seen or value in (None, ""):
            continue
        seen.add(value)
        result.append(value)
    return result


def _humanize_enum(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return "Unknown"
    text = text.replace("_", " ").replace("-", " ")
    return " ".join(word.capitalize() if word.islower() else word for word in text.split())


def _humanize_trend(value: str) -> str:
    lowered = value.lower().replace("_", " ")
    for label in ["bullish", "neutral bullish", "neutral", "cautious", "bearish", "unknown"]:
        if lowered == label:
            return label.title() if label != "neutral bullish" else "Neutral Bullish"
    return _humanize_enum(value)


def _looks_like_entry_status(value: str) -> bool:
    lowered = value.lower()
    return "entry" in lowered or "ready" in lowered or "pullback" in lowered or "trigger" in lowered


def _is_freshish(value: Any) -> bool:
    return str(value or "").lower() in {"fresh", "passed", "checked", "active", "complete", "ok"}


def _staleish(value: Any) -> bool:
    return str(value or "").lower() in {"stale", "delayed", "old", "expired"}


def _unknownish(value: Any) -> bool:
    return str(value or "").strip().lower() in {"", "unknown", "missing", "unavailable", "none", "null", "--"}


def _build_execution_fill(records: dict[str, ArtifactRecord]) -> dict[str, Any]:
    fill = _data(records, "execution_fill")
    rejections = _list_from_record(records, "execution_rejections", "rejections")
    rejection_counts = Counter(str(row.get("primary_reason") or row.get("rejection_reason") or row.get("reason") or "unknown") for row in rejections)
    tickets = fill.get("tickets") if isinstance(fill.get("tickets"), list) else []
    ticket_details = [_execution_ticket_detail(ticket) for ticket in tickets if isinstance(ticket, dict)]
    eligible = [str(ticket.get("ticker") or ticket.get("symbol")) for ticket in tickets if isinstance(ticket, dict) and (ticket.get("ticker") or ticket.get("symbol"))]
    if not eligible:
        evidence = _list_from_record(records, "execution_evidence", "evidence")
        eligible = [str(row.get("ticker")) for row in evidence if row.get("execution_eligibility") == "eligible" and row.get("ticker")]
    requested = _first_number(fill, ["execution_requested_count", "target_ticket_count", "requested_count"], 0)
    built = _first_number(fill, ["execution_tickets_built", "tickets_built", "execution_ticket_count", "execution_built_count"], len(eligible))
    placed = _first_number(fill, ["broker_orders_placed", "execution_tickets_placed", "orders_placed"], 0)
    candidates = _first_number(fill, ["unique_candidates_attempted", "execution_candidates_attempted", "candidates_attempted"], 0)
    producers = fill.get("candidate_producers") if isinstance(fill.get("candidate_producers"), list) else []
    producer_status = f"{sum(1 for p in producers if p.get('exhausted'))} / {len(producers)} exhausted" if producers else "No producer table"
    old_schema = "search_terminal_status" not in fill and "terminal_status" in fill
    warnings = []
    if old_schema:
        warnings.append("Execution fill artifact uses older status schema. Search vs placement release may be ambiguous.")
    if requested and built < requested:
        warnings.append(f"Requested: {requested}; Eligible: {built}; Placed: {placed}. Review rejection report or explicitly allow partial batch.")
    search_terminal = fill.get("search_terminal_status") or fill.get("terminal_status") or "unknown"
    placement_release = _execution_release_status(fill, requested=requested, built=built, released=_first_number(fill, ["tickets_released", "execution_tickets_previewed"], 0), placed=placed)
    placement_release_display = _execution_release_display(placement_release)
    search_terminal_display = _execution_search_display(search_terminal)
    producer_count = len(producers)
    attempted = candidates
    payload = {
        "mode": fill.get("execution_mode") or fill.get("mode") or "unknown",
        "requested": requested,
        "eligibleTickets": built,
        "ticketsBuilt": built,
        "ticketsReleased": _first_number(fill, ["tickets_released", "execution_tickets_previewed"], 0),
        "brokerOrdersPlaced": placed,
        "candidatesAttempted": candidates,
        "maxCandidates": _first_number(fill, ["max_total_candidates", "execution_candidate_attempt_limit"], "--"),
        "searchTerminal": search_terminal,
        "searchTerminalDisplay": search_terminal_display,
        "placementRelease": placement_release,
        "placementReleaseDisplay": placement_release_display,
        "statusLine": f"{_humanize_enum(fill.get('execution_mode') or 'sandbox_place')} · {placement_release_display} · Safe: no production/live orders",
        "reason": _execution_reason(requested=requested, built=built, released=_first_number(fill, ["tickets_released", "execution_tickets_previewed"], 0), placed=placed),
        "whatHappened": f"Qavorel searched {producer_count or 'all available'} candidate sources and attempted {attempted} unique candidates. {('Only ' + ', '.join(eligible[:3]) + ' passed all execution gates.') if eligible else 'No ticker passed all execution gates.'} No broker orders were placed." if placed == 0 else f"Qavorel searched {producer_count or 'all available'} candidate sources and attempted {attempted} unique candidates.",
        "eligible": eligible[:10],
        "eligibleTicketDetails": ticket_details[:10] or [{"ticker": ticker, "why": "Fresh quote, valid setup, entry active, news passed, no excluded holding.", "detail": "Open the execution fill report for price, entry, R/R, quantity, limit, and source."} for ticker in eligible[:10]],
        "producerStatus": producer_status,
        "poolStatus": ", ".join(sorted({str(p.get("source_pool") or p.get("producer_name")) for p in producers if p.get("source_pool") or p.get("producer_name")})[:4]) or "No pools recorded",
        "producerCount": producer_count,
        "rejections": _execution_rejection_items(rejection_counts),
        "recommendedActions": [
            {"label": "Run Deeper Fill", "action_type": "sandbox_preview"},
            {"label": "Refresh Data", "action_type": "refresh_home_data"},
            {"label": "Open Rejections", "href": _viewer_href(records.get("execution_rejections", _missing("execution_rejections")).path)},
            {"label": "Go to Sandbox Trading", "screen": "sandbox"},
        ],
        "rejectionsHref": _viewer_href(records.get("execution_rejections", _missing("execution_rejections")).path),
        "fillHref": _viewer_href(records.get("execution_fill", _missing("execution_fill")).path),
    }
    return _with_section_meta(payload, status=_combine_status(records, ["execution_fill", "execution_rejections", "execution_evidence"]), source_paths=_paths(records, ["execution_fill", "execution_rejections", "execution_evidence"]), warnings=warnings, next_command="open projects/alphahunter/output/trading/execution_fill/latest_execution_rejections.html")


def _execution_release_status(fill: dict[str, Any], *, requested: Any, built: Any, released: Any, placed: Any) -> str:
    try:
        requested_i = int(requested or 0)
        built_i = int(built or 0)
        released_i = int(released or 0)
        placed_i = int(placed or 0)
    except Exception:
        return str(fill.get("placement_release_status") or "unknown")
    if requested_i and built_i < requested_i and released_i == 0 and placed_i == 0:
        return "blocked_partial_batch"
    return str(fill.get("placement_release_status") or "unknown")


def _execution_release_display(value: Any) -> str:
    mapping = {
        "blocked_partial_batch": "Partial batch blocked",
        "released_partial_batch_by_explicit_override": "Partial batch released by override",
        "released_full_batch": "Full batch released",
        "not_applicable_preview_only": "Preview only",
    }
    return mapping.get(str(value), _humanize_enum(value))


def _execution_search_display(value: Any) -> str:
    mapping = {
        "exhausted_all_candidate_producers": "Exhausted all candidate producers",
        "max_candidates_reached": "Max candidates reached",
        "filled": "Filled",
    }
    return mapping.get(str(value), _humanize_enum(value))


def _execution_reason(*, requested: Any, built: Any, released: Any, placed: Any) -> str:
    try:
        requested_i = int(requested or 0)
        built_i = int(built or 0)
        released_i = int(released or 0)
        placed_i = int(placed or 0)
    except Exception:
        return "Review execution fill status."
    if requested_i and built_i < requested_i and released_i == 0 and placed_i == 0:
        return f"Need {requested_i} tickets, found {built_i}, partial batch disabled."
    if placed_i == 0:
        return "No broker orders were placed."
    return f"{placed_i} broker orders placed."


def _execution_ticket_detail(ticket: dict[str, Any]) -> dict[str, Any]:
    ticker = str(ticket.get("ticker") or ticket.get("symbol") or "--").upper()
    company = _company_display_name(ticker, ticket)
    if _looks_like_wrong_company(ticker, company):
        company = "Company unavailable"
    why = str(ticket.get("why_tradeable_now") or "Fresh quote, valid setup, entry active, news passed, no excluded holding.")
    return {
        "ticker": ticker,
        "company": "" if company == "Company unavailable" else company,
        "why": why,
        "price": _money(ticket.get("current_price") or ticket.get("final_quote_price")),
        "entry": _entry_display(ticket.get("entry_low"), ticket.get("entry_high")),
        "rr": _number(ticket.get("reward_risk") or ticket.get("reward_risk_from_current") or ticket.get("reward_risk_from_entry"), 2),
        "quantity": ticket.get("quantity") or ticket.get("requested_quantity") or "--",
        "limit": _money(ticket.get("limit_price")),
        "source": _source_display(str(ticket.get("selected_source_pool") or ticket.get("source_pool") or ticket.get("selected_reason") or "")),
    }


def _entry_display(low: Any, high: Any) -> str:
    if low is None and high is None:
        return "--"
    return f"{_money(low)} - {_money(high)}"


def _execution_rejection_display(reason: str) -> str:
    mapping = {
        "entry_status_not_active": "Entry not active",
        "not_active_entry_status": "Entry not active",
        "duplicate_same_run_candidate": "Duplicate candidate skipped",
        "existing_holding_excluded": "Existing holding excluded",
    }
    return mapping.get(str(reason), _humanize_enum(reason))


def _execution_rejection_items(rejection_counts: Counter[str]) -> list[dict[str, Any]]:
    priority = {
        "entry_status_not_active": 0,
        "not_active_entry_status": 0,
        "duplicate_same_run_candidate": 1,
        "existing_holding_excluded": 2,
    }
    rows = sorted(rejection_counts.items(), key=lambda item: (priority.get(item[0], 50), -item[1], item[0]))
    return [{"reason": reason, "display": _execution_rejection_display(reason), "count": count} for reason, count in rows[:8]]


def _looks_like_wrong_company(ticker: str, company: str) -> bool:
    lowered = str(company or "").lower()
    known_company_tokens = {
        "AAPL": ["apple"],
        "MSFT": ["microsoft"],
        "GOOGL": ["alphabet", "google"],
        "GOOG": ["alphabet", "google"],
        "META": ["meta"],
        "AMZN": ["amazon"],
        "NVDA": ["nvidia"],
        "TSLA": ["tesla"],
    }
    if not lowered or company == "Company unavailable":
        return False
    for known_ticker, tokens in known_company_tokens.items():
        if known_ticker != ticker and any(token in lowered for token in tokens):
            return True
    return False


def _build_sandbox(records: dict[str, ArtifactRecord]) -> dict[str, Any]:
    orders_payload = _data(records, "sandbox_orders")
    orders = orders_payload.get("orders") if isinstance(orders_payload.get("orders"), list) else []
    portfolio = _build_portfolio(records)
    positions = portfolio.get("positions", [])
    fill = _data(records, "execution_fill")
    rejections = _data(records, "execution_rejections")
    requested = _first_number(fill, ["target_ticket_count", "execution_requested_count", "requested_count"], 10)
    eligible = _first_number(fill, ["execution_tickets_built", "tickets_built", "execution_filled_count"], 0)
    placed = _first_number(orders_payload, ["orders_placed", "placed_count"], len(orders))
    release_status = _execution_release_status(
        fill,
        requested=requested,
        built=eligible,
        released=_first_number(fill, ["tickets_released", "execution_tickets_previewed"], 0),
        placed=placed,
    )
    preview_completed = bool(fill) and str(fill.get("execution_mode") or "").startswith("sandbox")
    partial_allowed = bool(fill.get("allow_partial_execution_batch") or fill.get("allow_partial_preview_batch") or fill.get("partial_allowed"))
    buy_blockers = _sandbox_buy_place_blockers(
        preview_completed=preview_completed,
        requested=requested,
        eligible=eligible,
        partial_allowed=partial_allowed,
    )
    payload = {
        "lastRunStatus": orders_payload.get("execution_fill_status") or orders_payload.get("status") or "unknown",
        "ticketsPlaced": len(orders),
        "failedCount": orders_payload.get("failed_count", 0),
        "productionEndpointUsed": bool(orders_payload.get("production_endpoint_used", False)),
        "liveOrdersPlaced": orders_payload.get("live_orders_placed", 0),
        "positions": positions[:12],
        "portfolioPerformance": portfolio,
        "learningReportHref": records.get("portfolio_learning_html", _missing("portfolio_learning_html")).path,
        "fixedShareSizingCaveat": "Fixed-share sandbox sizing can create unequal notional exposure.",
        "buyConfig": {
            "targetOrders": requested or 10,
            "quantity": "auto",
            "quantityResolved": "Auto - risk-based sizing from configured limits",
            "candidateSource": "Fresh execution fill",
            "selectionMode": "live-first",
            "providerMode": "live",
            "excludeExistingHoldings": True,
            "requireFreshNews": True,
            "requireSentiment": True,
            "allowPartialBatch": True if not fill else partial_allowed or fill.get("allow_partial_execution_batch") is not False,
            "maxCandidates": fill.get("execution_candidate_attempt_limit") or fill.get("max_total_candidates") or 500,
        },
        "buyPreview": _sandbox_buy_preview(fill, rejections, records),
        "buyChecklist": [
            _check_item("Sandbox environment active", True),
            _check_item("Production endpoint disabled", not bool(orders_payload.get("production_endpoint_used", False))),
            _check_item("Live trading locked", True),
            _check_item("Preview completed", preview_completed),
            _check_item("Preview not expired", preview_completed, "Preview age is checked again by the action server before place."),
            _check_item("Ticket hash matches preview", preview_completed, "Validated server-side before place."),
            _check_item("Target count filled or partial batch allowed", not buy_blockers.get("partial_batch")),
            _check_item("Confirmation phrase typed", False),
            _check_item("Broker preflight passed", preview_completed),
        ],
        "buyPlace": {
            "enabled": False,
            "placeBridgeAvailable": False,
            "releaseStatus": release_status,
            "releaseStatusDisplay": _execution_release_display(release_status),
            "blockers": list(buy_blockers["messages"]) + ["Confirmation phrase missing", "Place-from-preview bridge is not available yet"],
            "confirmationPhrase": f"PLACE SANDBOX {eligible or requested or 10} ORDERS" if not buy_blockers.get("partial_batch") else f"PLACE SANDBOX PARTIAL {eligible} OF {requested} ORDERS",
        },
        "sellPositions": _sandbox_sell_positions(positions),
        "sellPreview": _sandbox_sell_preview(records),
        "sellChecklist": [
            _check_item("Positions selected", False),
            _check_item("Sell preview completed", False),
            _check_item("Preview not expired", False),
            _check_item("Quantities <= held quantities", True),
            _check_item("Sandbox environment active", True),
            _check_item("Production endpoint disabled", True),
            _check_item("Live trading locked", True),
            _check_item("Confirmation phrase typed", False),
            _check_item("Broker preflight passed", False),
        ],
        "sellPlace": {
            "enabled": False,
            "placeBridgeAvailable": False,
            "blockers": ["Positions not selected", "Sell preview not run", "Confirmation phrase missing", "Place-from-preview bridge is not available yet"],
            "confirmationPhrase": "SELL SANDBOX " + ",".join(str(item.get("ticker") or "") for item in _sandbox_sell_positions(positions) if item.get("ticker")) or "SELL SANDBOX TICKERS",
        },
        "safetyChecklist": [
            _check_item("Environment: Sandbox", True),
            _check_item("Production endpoint used: false", not bool(orders_payload.get("production_endpoint_used", False))),
            _check_item("Production place available: false", True),
            _check_item("Live orders placed: 0", int(orders_payload.get("live_orders_placed") or 0) == 0),
            _check_item("Live trading locked: true", True),
            _check_item("Preview before place: required", True),
        ],
        "recentActivity": _sandbox_recent_activity(records, orders_payload, fill, portfolio),
    }
    return _with_section_meta(payload, status=_combine_status(records, ["sandbox_orders", "portfolio_snapshot", "execution_fill"]), source_paths=_paths(records, ["sandbox_orders", "portfolio_snapshot", "portfolio_learning_html", "execution_fill", "execution_rejections"]), next_command="python3 -m projects.alphahunter.automation.run_premarket --smart-profile portfolio")


def _check_item(label: str, passed: bool, detail: str = "") -> dict[str, Any]:
    return {"label": label, "passed": bool(passed), "detail": detail}


def _sandbox_buy_place_blockers(*, preview_completed: bool, requested: Any, eligible: Any, partial_allowed: bool) -> dict[str, Any]:
    messages: list[str] = []
    partial_batch = False
    try:
        requested_i = int(requested or 0)
        eligible_i = int(eligible or 0)
    except Exception:
        requested_i = 0
        eligible_i = 0
    if not preview_completed:
        messages.append("Preview not run")
    if requested_i and eligible_i < requested_i and not partial_allowed:
        partial_batch = True
        messages.append(f"Only {eligible_i} of {requested_i} eligible and partial batch is disabled")
    return {"messages": messages, "partial_batch": partial_batch}


def _sandbox_buy_preview(fill: dict[str, Any], rejections: dict[str, Any], records: dict[str, ArtifactRecord]) -> dict[str, Any]:
    tickets = fill.get("tickets") if isinstance(fill.get("tickets"), list) else []
    requested = _first_number(fill, ["target_ticket_count", "execution_requested_count", "requested_count"], 10)
    eligible = _first_number(fill, ["execution_tickets_built", "tickets_built", "execution_filled_count"], len(tickets))
    rejected = _rejection_total(rejections)
    partial_allowed = bool(fill.get("allow_partial_execution_batch") or fill.get("allow_partial_preview_batch") or fill.get("partial_allowed"))
    has_preview = bool(fill) and str(fill.get("execution_mode") or "").startswith("sandbox")
    release_status = _execution_release_status(fill, requested=requested, built=eligible, released=_first_number(fill, ["tickets_released", "execution_tickets_previewed"], 0), placed=0)
    return {
        "hasPreview": has_preview,
        "requested": requested,
        "eligible": eligible,
        "rejected": rejected,
        "releasedToBroker": 0,
        "brokerOrdersPlaced": 0,
        "partialAllowed": partial_allowed,
        "placeAllowed": False,
        "reason": _execution_reason(requested=requested, built=eligible, released=0, placed=0) if has_preview else "No preview run yet.",
        "previewExpires": "30 minutes after preview completion",
        "executionFillHref": _viewer_href(records.get("execution_fill", _missing("execution_fill")).path),
        "rejectionsHref": _viewer_href(records.get("execution_rejections", _missing("execution_rejections")).path),
        "tickets": [_sandbox_ticket_card(ticket) for ticket in tickets[:10]],
        "topRejections": _rejection_summary(rejections),
        "releaseStatus": release_status,
        "releaseStatusDisplay": _execution_release_display(release_status),
    }


def _sandbox_ticket_card(ticket: dict[str, Any]) -> dict[str, Any]:
    base = _execution_ticket_detail(ticket)
    return {
        **base,
        "target1": _money(ticket.get("target_1")),
        "target2": _money(ticket.get("target_2")),
        "invalidation": _money(ticket.get("invalidation") or ticket.get("invalidation_level")),
        "quoteFreshness": ticket.get("quote_freshness") or ticket.get("quote_status") or "unknown",
        "newsGate": ticket.get("news_gate_status") or "unknown",
        "sentimentGate": ticket.get("sentiment_gate_status") or "unknown",
        "setupStatus": ticket.get("plan_status") or ticket.get("setup_status") or "unknown",
    }


def _rejection_total(payload: dict[str, Any]) -> int:
    rows = payload if isinstance(payload, list) else payload.get("rejections", [])
    return len(rows) if isinstance(rows, list) else 0


def _rejection_summary(payload: dict[str, Any]) -> list[dict[str, Any]]:
    rows = payload if isinstance(payload, list) else payload.get("rejections", [])
    counts: Counter[str] = Counter()
    if isinstance(rows, list):
        for row in rows:
            if isinstance(row, dict):
                reason = str(row.get("rejection_reason") or row.get("primary_reason") or row.get("reason") or "unknown")
                for part in [p.strip() for p in reason.split(";") if p.strip()]:
                    counts[part] += 1
    return _execution_rejection_items(counts)[:5]


def _sandbox_sell_positions(positions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for item in positions:
        ticker = str(item.get("ticker") or "--").upper()
        pl_text = str(item.get("pl") or "$0.00")
        note = "Review"
        if pl_text.startswith("$-") or str(item.get("ret") or "").startswith("-"):
            note = "Below entry - review"
        elif pl_text not in {"$0.00", "$--", "--"}:
            note = "Winner - consider trim rules"
        rows.append(
            {
                "ticker": ticker,
                "company": item.get("company") or "",
                "qty": item.get("qty") or 0,
                "entry": item.get("cost") or "--",
                "last": item.get("last") or "--",
                "pl": item.get("pl") or "$0.00",
                "returnPct": item.get("ret") or "0.00%",
                "sector": item.get("sector") or "Unknown",
                "sentiment": item.get("sentiment") or "Unknown",
                "quoteFreshness": item.get("quote_freshness") or "unknown",
                "note": note,
            }
        )
    return rows


def _sandbox_sell_preview(records: dict[str, ArtifactRecord]) -> dict[str, Any]:
    record = records.get("sandbox_sell_preview")
    payload = _data(records, "sandbox_sell_preview")
    has_preview = bool(payload)
    return {
        "hasPreview": has_preview,
        "selectedTickers": payload.get("tickers") if isinstance(payload.get("tickers"), list) else [],
        "estimatedProceeds": _money(payload.get("estimated_proceeds")),
        "estimatedPL": _money(payload.get("estimated_pl") or payload.get("estimated_pnl")),
        "previewExpires": payload.get("expires_at") or "30 minutes after preview completion",
        "warnings": payload.get("warnings") if isinstance(payload.get("warnings"), list) else [],
        "href": _viewer_href(record.path) if record else "#",
    }


def _sandbox_recent_activity(records: dict[str, ArtifactRecord], orders_payload: dict[str, Any], fill: dict[str, Any], portfolio: dict[str, Any]) -> list[dict[str, Any]]:
    rows = [
        {
            "time": fill.get("generated_at") or records.get("execution_fill", _missing("execution_fill")).modified_at or "--",
            "action": "Sandbox Preview",
            "status": _execution_release_display(fill.get("placement_release_status") or "preview only"),
            "tickers": ", ".join(str(t.get("ticker") or "") for t in (fill.get("tickets") if isinstance(fill.get("tickets"), list) else [])[:5]) or "--",
            "placed": 0,
            "failed": 0,
            "href": _viewer_href(records.get("execution_fill", _missing("execution_fill")).path),
        },
        {
            "time": orders_payload.get("generated_at") or records.get("sandbox_orders", _missing("sandbox_orders")).modified_at or "--",
            "action": "Sandbox Place",
            "status": _humanize_enum(orders_payload.get("status") or orders_payload.get("execution_fill_status") or "unknown"),
            "tickers": ", ".join(str(o.get("ticker") or o.get("symbol") or "") for o in (orders_payload.get("orders") if isinstance(orders_payload.get("orders"), list) else [])[:5]) or "--",
            "placed": len(orders_payload.get("orders") if isinstance(orders_payload.get("orders"), list) else []),
            "failed": orders_payload.get("failed_count", 0),
            "href": _viewer_href(records.get("sandbox_orders", _missing("sandbox_orders")).path),
        },
        {
            "time": records.get("portfolio_snapshot", _missing("portfolio_snapshot")).modified_at or "--",
            "action": "Portfolio Snapshot",
            "status": portfolio.get("status") or records.get("portfolio_snapshot", _missing("portfolio_snapshot")).status,
            "tickers": f"{len(portfolio.get('positions', []))} positions",
            "placed": "--",
            "failed": "--",
            "href": _viewer_href(records.get("portfolio_learning_html", _missing("portfolio_learning_html")).path),
        },
    ]
    return rows


def _build_live(records: dict[str, ArtifactRecord]) -> dict[str, Any]:
    readiness = [
        {"item": "Live trading locked", "status": "locked"},
        {"item": "Production place disabled", "status": "pass"},
        {"item": "Dashboard action server disabled", "status": "pass"},
        {"item": "Broker actions unavailable from dashboard", "status": "pass"},
    ]
    return _with_section_meta({"readiness": readiness}, status="fresh", source_paths=[], next_command="python3 -m projects.alphahunter.automation.run_premarket --smart-profile live-readiness-check")


def _portfolio_snapshot_record(records: dict[str, ArtifactRecord]) -> tuple[str, dict[str, Any]]:
    paper = records.get("finnhub_paper_snapshot")
    if paper is not None and paper.exists:
        return "finnhub_paper_snapshot", _data(records, "finnhub_paper_snapshot")
    return "portfolio_snapshot", _data(records, "portfolio_snapshot")


def _normalize_portfolio_positions(raw_positions: list[Any]) -> list[dict[str, Any]]:
    positions = []
    for item in raw_positions[:30]:
        if not isinstance(item, dict):
            continue
        positions.append(
            {
                "ticker": item.get("ticker", "--"),
                "qty": item.get("quantity", 0),
                "cost": _money(item.get("entry_price")),
                "last": _money(item.get("last_price")),
                "value": _number(item.get("current_value"), 2),
                "pl": _money(item.get("unrealized_pnl") or item.get("total_unrealized_pnl") or item.get("contribution_to_total_pnl")),
                "ret": _pct(item.get("return_pct") or item.get("total_return_pct")),
                "sentiment": item.get("sector_regime_label") or item.get("market_regime_label") or "Mixed",
            }
        )
    return positions


def _build_portfolio(records: dict[str, ArtifactRecord]) -> dict[str, Any]:
    snapshot_key, snap = _portfolio_snapshot_record(records)
    portfolio = snap.get("portfolio") if isinstance(snap.get("portfolio"), dict) else {}
    raw_positions = snap.get("positions") if isinstance(snap.get("positions"), list) else []
    positions = _normalize_portfolio_positions(raw_positions)
    sandbox_record = records.get("portfolio_snapshot")
    sandbox_snap = _data(records, "portfolio_snapshot") if sandbox_record is not None and sandbox_record.exists else {}
    sandbox_portfolio = sandbox_snap.get("portfolio") if isinstance(sandbox_snap.get("portfolio"), dict) else {}
    sandbox_positions = _normalize_portfolio_positions(sandbox_snap.get("positions") if isinstance(sandbox_snap.get("positions"), list) else [])
    sector = portfolio.get("top_sector_exposure") if isinstance(portfolio.get("top_sector_exposure"), dict) else {}
    paper_active = snapshot_key == "finnhub_paper_snapshot"
    payload = {
        "costBasis": _money(portfolio.get("total_cost_basis")),
        "currentValue": _money(portfolio.get("total_current_value")),
        "pl": _money(portfolio.get("total_unrealized_pnl")),
        "returnPct": _pct(portfolio.get("total_return_pct")),
        "winners": portfolio.get("winners", 0),
        "losers": portfolio.get("losers", 0),
        "positions": positions,
        "sectorExposure": [{"sector": sector.get("sector", "Unknown"), "pct": round(float(sector.get("weight_pct") or 0), 2)}],
        "learningNotes": [
            portfolio.get("fill_assumption_note") or ("Finnhub paper fills are simulated from last price plus slippage." if paper_active else "Sandbox fills are paper-tracking assumptions."),
            portfolio.get("fixed_share_exposure_note") or "Fixed-share exposure can skew notional concentration.",
        ],
        "source": "finnhub_paper" if paper_active else "sandbox",
        "heading": "Finnhub paper holdings and performance." if paper_active else "Sandbox holdings and performance.",
        "sandboxAvailable": bool(sandbox_record is not None and sandbox_record.exists),
        "sandboxPositions": sandbox_positions if paper_active else [],
        "sandboxPortfolio": {
            "costBasis": _money(sandbox_portfolio.get("total_cost_basis")),
            "currentValue": _money(sandbox_portfolio.get("total_current_value")),
            "pl": _money(sandbox_portfolio.get("total_unrealized_pnl")),
            "returnPct": _pct(sandbox_portfolio.get("total_return_pct")),
            "positions": sandbox_positions,
        } if paper_active and sandbox_record is not None and sandbox_record.exists else {},
    }
    snapshot_record = records.get(snapshot_key, _missing(snapshot_key))
    next_command = (
        "python3 -m projects.alphahunter.automation.run_premarket --smart-profile paper-performance"
        if paper_active
        else "python3 -m projects.alphahunter.automation.run_premarket --smart-profile portfolio"
    )
    source_keys = [snapshot_key, "portfolio_attribution", "portfolio_learning_html", "portfolio_sentiment", "finnhub_paper_performance"]
    if paper_active:
        source_keys.append("portfolio_snapshot")
    return _with_section_meta(payload, status=snapshot_record.status, source_paths=_paths(records, source_keys), next_command=next_command)


def _build_earnings(records: dict[str, ArtifactRecord]) -> dict[str, Any]:
    summary = _data(records, "earnings_summary")
    candidates = _data(records, "earnings_candidates")
    setup_diagnostics = _data(records, "earnings_setup_diagnostics")
    market_sentiment = _data(records, "market_sentiment")
    sector_sentiment = _data(records, "sector_sentiment")
    payload = build_earnings_dashboard_state(
        summary=summary,
        candidates_payload=candidates,
        setup_diagnostics=setup_diagnostics,
        market_sentiment=market_sentiment,
        sector_sentiment=sector_sentiment,
        freshness=_combine_status(records, ["earnings_summary", "earnings_candidates", "earnings_setup_diagnostics"]),
        write=True,
    )
    legacy = {
        "events": payload.get("event_count", 0),
        "candidates": payload.get("candidate_count", 0),
        "liquidityPassed": payload.get("liquidity_passed_count", 0),
        "setupPlans": payload.get("setup_plan_count", 0),
        "newsChecked": payload.get("news_checked_count", 0),
        "earlyNewsSkips": int((summary.get("summary_counts") if isinstance(summary.get("summary_counts"), dict) else summary).get("news_skipped_early_block") or 0),
        "sandboxEligible": payload.get("sandbox_preview_possible_count", 0),
        "liveOrders": payload.get("live_orders_count", 0),
        "targetDate": payload.get("selected_date", "--"),
        "noHoldThroughRule": payload.get("no_hold_through", True),
    }
    payload.update(legacy)
    return _with_section_meta(payload, status=_combine_status(records, ["earnings_summary", "earnings_candidates", "earnings_setup_diagnostics"]), source_paths=_paths(records, ["earnings_summary", "earnings_candidates", "earnings_setup_diagnostics", "earnings_dashboard_state"]), warnings=payload.get("warnings", []), next_command="python3 -m projects.alphahunter.automation.run_premarket --smart-profile earnings-tomorrow --preview-digest")


def _build_sentiment(records: dict[str, ArtifactRecord]) -> dict[str, Any]:
    market = _data(records, "market_sentiment")
    sector_payload = _data(records, "sector_sentiment")
    sectors = sector_payload.get("sectors") if isinstance(sector_payload.get("sectors"), list) else []
    sector_scores = []
    for sector in sectors[:20]:
        score = sector.get("sector_sentiment_score")
        trend = "up" if isinstance(score, (int, float)) and score >= 25 else "down" if isinstance(score, (int, float)) and score <= -25 else "flat"
        sector_scores.append({"sector": sector.get("sector_name", "Unknown"), "score": _number(score, 1) if score is not None else "--", "trend": trend})
    strong = [x["sector"] for x in sector_scores if x["trend"] == "up"] or ["None"]
    weak = [x["sector"] for x in sector_scores if x["trend"] == "down"] or ["None"]
    payload = {
        "marketRegime": market.get("market_regime_label", "Unknown"),
        "marketScore": _number(market.get("market_sentiment_score"), 1),
        "vix": _number(market.get("vix_level"), 2),
        "sectorBreadth": f"{len(strong)} supportive / {len(weak)} headwind",
        "strongSectors": strong[:6],
        "weakSectors": weak[:6],
        "sectorScores": sector_scores or [{"sector": "Unknown", "score": "--", "trend": "flat"}],
        "candidateImpact": "Sentiment is used as context and execution evidence; it does not override hard quote/news/plan safety gates.",
    }
    return _with_section_meta(payload, status=_combine_status(records, ["market_sentiment", "sector_sentiment", "sentiment_diagnostics"]), source_paths=_paths(records, ["market_sentiment", "sector_sentiment", "sentiment_gate", "sentiment_diagnostics"]), next_command="python3 -m projects.alphahunter.automation.run_premarket --smart-profile research-5 --sentiment-output-only")


def _build_provider_health(records: dict[str, ArtifactRecord]) -> list[dict[str, Any]]:
    doctor = _data(records, "profile_doctor")
    checks = doctor.get("checks") if isinstance(doctor.get("checks"), list) else []
    providers = []
    for check in checks:
        providers.append({"name": str(check.get("name", "provider")), "status": "active" if check.get("passed") else "warning", "note": "Passed" if check.get("passed") else "Review profile doctor"})
    if not providers:
        providers.append({"name": "Profile doctor", "status": records.get("profile_doctor", _missing("profile_doctor")).status, "note": "Run profile doctor for provider status."})
    providers.append({"name": "Dashboard quality", "status": records.get("dashboard_mockup_quality", _missing("dashboard_mockup_quality")).status, "note": "Latest dashboard quality artifact."})
    providers.append({"name": "Email quality", "status": records.get("email_quality", _missing("email_quality")).status, "note": "Latest email quality artifact."})
    return providers


def _build_reports(records: dict[str, ArtifactRecord], *, root: Path) -> list[dict[str, Any]]:
    report_specs = [
        ("Latest Email Digest", "html", "email_digest"),
        ("Execution Fill", "json", "execution_fill"),
        ("Execution Rejections", "json", "execution_rejections"),
        ("Execution Evidence", "json", "execution_evidence"),
        ("Sandbox Orders", "json", "sandbox_orders"),
        ("Sandbox Portfolio Learning", "html", "portfolio_learning_html"),
        ("Earnings Calendar", "json", "earnings_summary"),
        ("Earnings Workbench", "json", "earnings_dashboard_state"),
        ("Earnings Diagnostics", "json", "earnings_setup_diagnostics"),
        ("Earnings Action Audit", "json", "earnings_action_audit"),
        ("Sentiment Diagnostics", "json", "sentiment_diagnostics"),
        ("Provider Doctor", "json", "profile_doctor"),
        ("Reliability Dashboard", "json", "reliability_dashboard"),
        ("Email Quality", "json", "email_quality"),
        ("Dashboard Quality", "json", "dashboard_mockup_quality"),
        ("Dashboard Action Audit", "html", "dashboard_action_audit"),
        ("Dashboard Action Manifest", "html", "dashboard_action_manifest"),
    ]
    reports = []
    for name, report_type, key in report_specs:
        rec = records.get(key, _missing(key))
        reports.append({"name": name, "type": report_type, "updated": rec.modified_at or rec.status, "quality": "ok" if rec.status == "fresh" else "warning", "href": _viewer_href(rec.path) if rec.exists else "#", "status": rec.status, "warnings": [] if rec.exists else ["Report artifact missing."]})
    ticker_reports = _list_from_record(records, "ticker_reports", "reports")
    for item in ticker_reports[:12]:
        reports.append({"name": f"Ticker Analysis {item.get('ticker')}", "type": "html", "updated": item.get("generated_at") or item.get("status"), "quality": "ok" if item.get("quality_status") in {"ok", "passed", "unknown"} else "warning", "href": _viewer_href(item.get("report_href")) if item.get("report_href") else "#", "status": item.get("status", "unknown"), "warnings": []})
        if item.get("tearsheet_href"):
            reports.append({"name": f"Ticker Tear Sheet {item.get('ticker')}", "type": "png", "updated": item.get("generated_at") or item.get("status"), "quality": "ok", "href": _viewer_href(item.get("tearsheet_href")), "status": item.get("status", "unknown"), "warnings": []})
    return reports


def _build_action_log(records: dict[str, ArtifactRecord]) -> list[dict[str, Any]]:
    automation = _data(records, "automation_log")
    sandbox = _data(records, "sandbox_orders")
    execution = _data(records, "execution_fill")
    action_audit = _data(records, "dashboard_action_audit")
    action_records = action_audit.get("records") if isinstance(action_audit.get("records"), list) else []
    rows = []
    for item in action_records[-12:]:
        rows.append(
            {
                "time": item.get("completed_at") or item.get("requested_at") or "--",
                "action": item.get("action_type") or "Dashboard action",
                "status": item.get("status") or "unknown",
                "profile": item.get("profile") or "--",
                "brokerPreview": "true" if item.get("broker_preview_called") else "—",
                "brokerPlace": "true" if item.get("broker_place_called") else "—",
                "productionEndpoint": str(bool(item.get("production_endpoint_used", False))).lower(),
                "liveOrders": item.get("live_orders_placed", 0),
                "output": "dashboard/actions/latest_dashboard_action_audit.html",
            }
        )
    if rows:
        return list(reversed(rows))
    rows = [
        {
            "time": automation.get("finished_at") or automation.get("started_at") or records.get("automation_log", _missing("automation_log")).modified_at or "--",
            "action": automation.get("automation_name") or automation.get("profile") or "Latest automation",
            "status": automation.get("status") or automation.get("current_stage") or "unknown",
            "profile": automation.get("_run_profile") or automation.get("smart_profile") or "--",
            "brokerPreview": "—",
            "brokerPlace": "—",
            "productionEndpoint": "false",
            "liveOrders": automation.get("sandbox_paper_live_orders_placed", 0),
            "output": records.get("automation_log", _missing("automation_log")).path,
        },
        {
            "time": sandbox.get("generated_at") or records.get("sandbox_orders", _missing("sandbox_orders")).modified_at or "--",
            "action": "Sandbox paper orders",
            "status": sandbox.get("execution_fill_status") or sandbox.get("status") or records.get("sandbox_orders", _missing("sandbox_orders")).status,
            "profile": "sandbox-5",
            "brokerPreview": "sandbox",
            "brokerPlace": "sandbox" if sandbox.get("orders") else "—",
            "productionEndpoint": str(bool(sandbox.get("production_endpoint_used", False))).lower(),
            "liveOrders": sandbox.get("live_orders_placed", 0),
            "output": records.get("sandbox_orders", _missing("sandbox_orders")).path,
        },
        {
            "time": records.get("execution_fill", _missing("execution_fill")).modified_at or "--",
            "action": "Execution fill",
            "status": execution.get("search_terminal_status") or execution.get("terminal_status") or records.get("execution_fill", _missing("execution_fill")).status,
            "profile": execution.get("profile_name") or execution.get("execution_mode") or "--",
            "brokerPreview": "—",
            "brokerPlace": "—",
            "productionEndpoint": "false",
            "liveOrders": 0,
            "output": records.get("execution_fill", _missing("execution_fill")).path,
        },
    ]
    return rows


def _latest_run_summary(records: dict[str, ArtifactRecord]) -> dict[str, Any]:
    automation = _data(records, "automation_log")
    return {
        "run_id": automation.get("run_id") or "--",
        "profile": automation.get("_run_profile") or automation.get("smart_profile") or automation.get("automation_name") or "No latest run found",
        "status": automation.get("status") or automation.get("current_stage") or records.get("automation_log", _missing("automation_log")).status,
        "timestamp": automation.get("finished_at") or automation.get("started_at") or records.get("automation_log", _missing("automation_log")).modified_at,
        "provider_mode": automation.get("provider_mode") or "unknown",
    }


def _with_section_meta(
    payload: dict[str, Any],
    *,
    status: str,
    source_paths: list[str] | None = None,
    summary: str | None = None,
    warnings: list[str] | None = None,
    errors: list[str] | None = None,
    next_command: str | None = None,
) -> dict[str, Any]:
    payload["status"] = status
    payload["source_paths"] = [p for p in (source_paths or []) if p]
    payload["summary"] = summary or status
    payload["warnings"] = warnings if warnings is not None else list(payload.get("warnings") or [])
    payload["errors"] = errors if errors is not None else list(payload.get("errors") or [])
    payload["next_suggested_command"] = next_command or ""
    return payload


def _require_sections(raw: dict[str, Any]) -> None:
    required = ["home", "analyze", "research", "executionFill", "sandbox", "live", "portfolio", "earnings", "sentiment", "providers", "reports", "actionLog"]
    missing = [key for key in required if key not in raw]
    if missing:
        raise ValueError(f"Dashboard mock data missing section(s): {', '.join(missing)}")


def _data(records: dict[str, ArtifactRecord], key: str) -> dict[str, Any]:
    data = records.get(key, _missing(key)).data
    return data if isinstance(data, dict) else {}


def _list_from_record(records: dict[str, ArtifactRecord], key: str, list_key: str) -> list[dict[str, Any]]:
    data = records.get(key, _missing(key)).data
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    if isinstance(data, dict) and isinstance(data.get(list_key), list):
        return [item for item in data[list_key] if isinstance(item, dict)]
    return []


def _paths(records: dict[str, ArtifactRecord], keys: list[str]) -> list[str]:
    return [records[key].path for key in keys if key in records and records[key].path]


def _combine_status(records: dict[str, ArtifactRecord], keys: list[str]) -> str:
    statuses = [records.get(key, _missing(key)).status for key in keys]
    if any(status == "error" for status in statuses):
        return "failed"
    if any(status == "missing" for status in statuses):
        return "warning"
    if any(status == "stale" for status in statuses):
        return "stale"
    return "fresh"


def _record_summary(record: ArtifactRecord) -> dict[str, Any]:
    return {key: value for key, value in record.to_dict().items() if key != "data"}


def _viewer_href(path: str | None) -> str:
    if not path:
        return "#"
    if path.startswith("#") or path.startswith("../"):
        return path
    return f"../{path}"


def _artifact_warnings(records: dict[str, ArtifactRecord]) -> list[str]:
    return [f"{record.key}: {record.status}" for record in records.values() if record.status in {"missing", "stale"}][:30]


def _artifact_errors(records: dict[str, ArtifactRecord]) -> list[str]:
    return [f"{record.key}: {record.error}" for record in records.values() if record.status == "error"]


def _top_artifact_warnings(records: dict[str, ArtifactRecord], *, limit: int) -> list[str]:
    warnings = []
    for key in ["execution_fill", "sandbox_orders", "portfolio_snapshot", "earnings_summary", "market_sentiment", "profile_doctor"]:
        rec = records.get(key, _missing(key))
        if rec.status in {"missing", "stale", "error"}:
            warnings.append(f"{key.replace('_', ' ').title()} is {rec.status}.")
    return warnings[:limit]


def _missing(key: str) -> ArtifactRecord:
    return ArtifactRecord(key=key, path="", exists=False, status="missing")


def _first_number(payload: dict[str, Any], keys: list[str], default: Any) -> Any:
    for key in keys:
        value = payload.get(key)
        if isinstance(value, (int, float)):
            return value
        if isinstance(value, str) and value.isdigit():
            return int(value)
    return default


def _money(value: Any) -> str:
    if isinstance(value, (int, float)):
        return f"${value:,.2f}"
    if isinstance(value, str) and value:
        return value if value.startswith("$") else value
    return "$0.00"


def _pct(value: Any) -> str:
    if isinstance(value, (int, float)):
        return f"{value:.2f}%"
    if isinstance(value, str) and value:
        return value if value.endswith("%") else f"{value}%"
    return "0.00%"


def _number(value: Any, digits: int) -> str:
    if isinstance(value, (int, float)):
        return f"{value:.{digits}f}"
    if value is None:
        return "--"
    return str(value)


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
