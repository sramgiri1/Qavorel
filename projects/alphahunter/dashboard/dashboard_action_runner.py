"""Whitelisted dashboard action runner."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .dashboard_action_audit import write_action_audit
from .dashboard_action_preflight import preflight_dashboard_action
from .dashboard_action_security import redact_args, redact_payload
from .dashboard_action_store import write_action_status_by_id, write_preview_manifest, utc_now
from .dashboard_action_types import DashboardActionRequest, DashboardActionResult, DashboardCommandSpec, DashboardPreviewManifest
from .dashboard_config import DASHBOARD_ACTION_MANIFEST_HTML, DASHBOARD_ACTION_MANIFEST_JSON
from .dashboard_earnings_workbench import write_earnings_action_audit
from .dashboard_etrade_connection import OAUTH_ACTIONS, dashboard_etrade_action, safe_action_data


EXECUTION_FILL_JSON = Path("projects/alphahunter/output/trading/execution_fill/latest_execution_fill.json")
EXECUTION_FILL_HTML = Path("projects/alphahunter/output/trading/execution_fill/latest_execution_fill.html")
SANDBOX_ORDERS_HTML = Path("projects/alphahunter/output/trading/sandbox_paper/latest_sandbox_paper_orders.html")
SANDBOX_SELL_JSON = Path("projects/alphahunter/output/trading/sandbox_paper/latest_sandbox_sell_orders.json")
SANDBOX_SELL_HTML = Path("projects/alphahunter/output/trading/sandbox_paper/latest_sandbox_sell_orders.html")
PRODUCTION_PREVIEW_HTML = Path("projects/alphahunter/output/trading/production_preview/latest_production_preview.html")
LIVE_CANARY_HTML = Path("projects/alphahunter/output/trading/live_canary/latest_live_canary_dry_run.html")
TICKER_ANALYSIS_HTML = Path("projects/alphahunter/output/analysis/ticker/latest_ticker_analysis.html")
TICKER_ANALYSIS_QUALITY_HTML = Path("projects/alphahunter/output/analysis/ticker/latest_ticker_analysis_quality.html")


@dataclass
class DashboardActionRunnerConfig:
    timeout_minutes: int = 60
    dry_run: bool = False
    auto_refresh_after_action: bool = True
    dashboard_actions_enabled: bool = False
    dashboard_action_token: str = ""


def run_dashboard_action(request: DashboardActionRequest, *, config: DashboardActionRunnerConfig | None = None) -> DashboardActionResult:
    cfg = config or DashboardActionRunnerConfig()
    action_id = request.action_id or f"dash-{uuid.uuid4().hex[:12]}"
    requested_at = request.requested_at or utc_now()
    preflight = preflight_dashboard_action(request.action_type, request.payload)
    status_payload = {
        "action_id": action_id,
        "action_type": request.action_type,
        "requested_at": requested_at,
        "started_at": utc_now(),
        "status": "running" if preflight.ok else preflight.status,
        "current_stage": "preflight" if not preflight.ok else "running command",
        "progress_message": "Dashboard action preflight completed." if preflight.ok else "Dashboard action blocked by preflight.",
        "warnings": preflight.warnings,
        "errors": preflight.errors,
        "output_paths": {},
    }
    write_action_status_by_id(action_id, status_payload)
    if not preflight.ok:
        result = DashboardActionResult(
            action_id=action_id,
            action_type=request.action_type,
            status=preflight.status,
            message="; ".join(preflight.errors) or "Dashboard action blocked.",
            warnings=preflight.warnings,
            errors=preflight.errors,
            preflight_status=preflight.status,
            current_stage="preflight",
        )
        _finish_action(action_id, result, requested_at, request.payload)
        return result

    if request.action_type in OAUTH_ACTIONS:
        oauth_payload = dashboard_etrade_action(request.action_type, preflight.normalized_payload)
        status = str(oauth_payload.get("status") or "failed")
        result = DashboardActionResult(
            action_id=action_id,
            action_type=request.action_type,
            status="completed" if status in {"connected", "succeeded", "login_url_ready", "account_selection_required", "cancelled"} else "failed",
            message=str(oauth_payload.get("message") or "E*TRADE connection action completed."),
            profile=f"etrade-{preflight.normalized_payload.get('environment', 'sandbox')}",
            output_paths=_default_output_paths(request.action_type),
            warnings=list(oauth_payload.get("warnings", [])),
            errors=list(oauth_payload.get("errors", [])),
            mutating=True,
            broker_preview_called=False,
            broker_place_called=False,
            production_place_called=False,
            production_endpoint_used=False,
            live_orders_placed=0,
            preflight_status=preflight.status,
            current_stage=str(oauth_payload.get("repair_state") or "completed"),
            data=oauth_payload,
        )
        if cfg.auto_refresh_after_action:
            _refresh_dashboard_artifacts(cfg)
        _finish_action(action_id, result, requested_at, preflight.normalized_payload)
        return result

    try:
        command = build_dashboard_command(request.action_type, preflight.normalized_payload, dry_run=cfg.dry_run)
    except ValueError as exc:
        result = DashboardActionResult(
            action_id=action_id,
            action_type=request.action_type,
            status="blocked",
            message=str(exc),
            errors=[str(exc)],
            preflight_status=preflight.status,
            current_stage="command_build",
        )
        _finish_action(action_id, result, requested_at, preflight.normalized_payload)
        return result

    if cfg.dry_run:
        result = DashboardActionResult(
            action_id=action_id,
            action_type=request.action_type,
            status="completed",
            message="Dashboard action dry run completed. No workflow was executed.",
            profile=command.profile,
            args_redacted=redact_args(command.args),
            command_args_redacted=redact_args(command.args),
            output_paths=_default_output_paths(request.action_type),
            mutating=command.mutating,
            broker_preview_called=False,
            broker_place_called=False,
            production_place_called=False,
            production_endpoint_used=False,
            live_orders_placed=0,
            preflight_status=preflight.status,
        )
        if request.action_type in {"sandbox_preview", "sandbox_sell_preview"}:
            manifest = _write_preview_manifest_from_latest(action_id, request.action_type, preflight.normalized_payload, dry_run=True)
            result.preview_manifest_id = manifest.get("dashboard_preview_id")
            result.output_paths["preview_manifest_html"] = str(DASHBOARD_ACTION_MANIFEST_HTML)
        _finish_action(action_id, result, requested_at, preflight.normalized_payload)
        return result

    completed = subprocess.run(command.args, capture_output=True, text=True, timeout=max(1, int(cfg.timeout_minutes)) * 60)
    if cfg.auto_refresh_after_action and request.action_type != "refresh_dashboard":
        _refresh_dashboard_artifacts(cfg)

    status = "completed" if completed.returncode == 0 else "failed"
    warnings: list[str] = []
    errors: list[str] = []
    if completed.returncode != 0:
        errors.append((completed.stderr or completed.stdout or "Dashboard action command failed.").strip()[-2000:])
    result = DashboardActionResult(
        action_id=action_id,
        action_type=request.action_type,
        status=status,
        message=f"{request.action_type} {'completed' if status == 'completed' else 'failed'} with exit code {completed.returncode}.",
        profile=command.profile,
        args_redacted=redact_args(command.args),
        command_args_redacted=redact_args(command.args),
        output_paths=_default_output_paths(request.action_type),
        warnings=warnings,
        errors=errors,
        mutating=command.mutating,
        broker_preview_called=bool(command.broker_preview_expected and completed.returncode == 0),
        broker_place_called=bool(command.broker_place_expected and completed.returncode == 0),
        production_place_called=False,
        production_endpoint_used=bool(command.production_endpoint_expected and completed.returncode == 0),
        live_orders_placed=0,
        preflight_status=preflight.status,
    )
    if status == "completed" and request.action_type in {"sandbox_preview", "sandbox_sell_preview"}:
        manifest = _write_preview_manifest_from_latest(action_id, request.action_type, preflight.normalized_payload, dry_run=False)
        result.preview_manifest_id = manifest.get("dashboard_preview_id")
        result.output_paths["preview_manifest_html"] = str(DASHBOARD_ACTION_MANIFEST_HTML)
    _finish_action(action_id, result, requested_at, preflight.normalized_payload)
    return result


def build_dashboard_command(action_type: str, payload: dict[str, Any] | None = None, *, dry_run: bool = False) -> DashboardCommandSpec:
    payload = dict(payload or {})
    py = sys.executable
    run = [py, "-m", "projects.alphahunter.automation.run_premarket"]
    dashboard = [py, "-m", "projects.alphahunter.dashboard.qavorel_dashboard"]

    if action_type == "analyze_ticker":
        args = run + ["--smart-profile", "ticker-analysis", "--ticker", str(payload["ticker"]), "--ticker-analysis-period", _period(payload.get("period")), "--ticker-analysis-interval", _interval(payload.get("interval"))]
        if payload.get("chart_pack", True):
            args.append("--ticker-analysis-chart-pack")
        if payload.get("send_email"):
            args.append("--send-ticker-analysis-email")
        else:
            args.append("--ticker-analysis-output-only")
        return DashboardCommandSpec(action_type, "ticker-analysis", args)

    if action_type == "run_research":
        return DashboardCommandSpec(action_type, "research-5", run + ["--smart-profile", "research-5", "--provider-mode", "live", "--selection-mode", str(payload.get("selection_mode") or "live-first"), "--preview-digest"])

    if action_type == "run_earnings":
        return DashboardCommandSpec(action_type, "earnings-tomorrow", run + ["--smart-profile", "earnings-tomorrow", "--provider-mode", "live", "--preview-digest"])

    if action_type in {"analyze_earnings_date", "post_event_earnings_recheck"}:
        source = str(payload.get("earnings_calendar_source") or "nasdaq")
        if source == "auto":
            source = "nasdaq"
        args = run + [
            "--smart-profile",
            "earnings-tomorrow",
            "--provider-mode",
            str(payload.get("provider_mode") or "live"),
            "--earnings-date",
            str(payload.get("earnings_date") or "tomorrow"),
            "--earnings-session",
            str(payload.get("earnings_session") or "all"),
            "--earnings-calendar-source",
            source,
            "--earnings-risk-mode",
            str(payload.get("earnings_risk_mode") or "conservative"),
            "--earnings-min-price",
            str(float(payload.get("earnings_min_price") or 5)),
            "--earnings-min-dollar-volume",
            str(float(payload.get("earnings_min_dollar_volume") or 10_000_000)),
            "--preview-digest",
        ]
        if payload.get("earnings_no_hold_through_event", True):
            args.append("--earnings-no-hold-through-event")
        if payload.get("earnings_include_unknown_time", True):
            args.append("--earnings-include-unknown-time")
        return DashboardCommandSpec(action_type, "earnings-tomorrow", args)

    if action_type in {
        "refresh_home_data",
        "refresh_market_data",
        "refresh_market_news",
        "refresh_sp500_news",
        "refresh_sector_news",
        "refresh_market_movers",
        "refresh_market_losers",
        "refresh_spy_quote",
    }:
        return DashboardCommandSpec(
            action_type,
            "home-refresh",
            [py, "-m", "projects.alphahunter.dashboard.dashboard_home_refresh", "--provider-mode", str(payload.get("provider_mode") or "live")],
        )

    if action_type in {"refresh_sandbox_pl"}:
        return DashboardCommandSpec(action_type, "portfolio", run + ["--smart-profile", "portfolio"])

    if action_type == "refresh_sentiment":
        return DashboardCommandSpec(action_type, "research-5", run + ["--smart-profile", "research-5", "--sentiment-output-only"])

    if action_type == "refresh_portfolio":
        return DashboardCommandSpec(action_type, "portfolio", run + ["--smart-profile", "portfolio"])

    if action_type == "run_sentiment":
        return DashboardCommandSpec(action_type, "research-5", run + ["--smart-profile", "research-5", "--sentiment-output-only"])

    if action_type == "run_profile_doctor":
        return DashboardCommandSpec(action_type, "profile-doctor", run + ["--profile-doctor"])

    if action_type == "run_reliability_check":
        return DashboardCommandSpec(action_type, "reliability", run + ["--smart-profile", "reliability"])

    if action_type == "refresh_dashboard":
        return DashboardCommandSpec(action_type, "dashboard", dashboard + ["--generate", "--real-artifacts"])

    if action_type == "sandbox_preview":
        args = run + [
            "--smart-profile",
            "sandbox-preview-5",
            "--provider-mode",
            "live",
            "--selection-mode",
            str(payload.get("selection_mode") or "live-first"),
            "--sandbox-paper-max-orders",
            str(int(payload.get("target_orders") or 5)),
            "--sandbox-paper-preview-only",
        ]
        quantity = payload.get("quantity")
        if quantity not in {None, "", "auto"}:
            args.extend(["--sandbox-paper-quantity", str(int(quantity))])
        if payload.get("exclude_existing_holdings", True):
            args.append("--sandbox-paper-exclude-existing-positions")
        if payload.get("allow_partial_preview", True) and payload.get("allow_partial_execution_batch", True):
            args.append("--allow-partial-preview-batch")
        else:
            args.append("--require-full-execution-batch")
        return DashboardCommandSpec(action_type, "sandbox-preview-5", args, broker_preview_expected=True)

    if action_type == "sandbox_sell_preview":
        args = run + [
            "--sandbox-paper-sell",
            ",".join(payload.get("tickers") or []),
            "--sandbox-paper-sell-quantity",
            str(int(payload.get("quantity") or 1)),
            "--sandbox-paper-sell-source",
            str(payload.get("sell_source") or "local-ledger"),
            "--sandbox-paper-sell-limit-source",
            str(payload.get("limit_source") or "current-price"),
            "--sandbox-paper-sell-preview-only",
        ]
        return DashboardCommandSpec(action_type, "sandbox-sell-preview", args, broker_preview_expected=True)

    if action_type == "production_preview":
        args = run + ["--smart-profile", "prod-preview-1", "--confirm-production-preview", "--selection-mode", str(payload.get("selection_mode") or "live-first")]
        return DashboardCommandSpec(action_type, "prod-preview-1", args, broker_preview_expected=True, production_endpoint_expected=True)

    if action_type == "live_canary_dry_run":
        args = run + ["--smart-profile", "live-canary-dry-run", "--confirm-production-preview", "--selection-mode", str(payload.get("selection_mode") or "live-first")]
        return DashboardCommandSpec(action_type, "live-canary-dry-run", args, broker_preview_expected=True)

    if action_type in {"sandbox_place_from_preview", "sandbox_sell_place_from_preview"}:
        raise ValueError("Safe place-from-dashboard-preview bridge is not available yet; refusing to rerun selection.")

    raise ValueError(f"Dashboard action is not runnable in this build: {action_type}")


def _finish_action(action_id: str, result: DashboardActionResult, requested_at: str, payload: dict[str, Any]) -> None:
    status_payload = result.to_dict()
    if result.action_type in OAUTH_ACTIONS:
        status_payload["data"] = safe_action_data(result.data)
    status_payload.update(
        {
            "requested_at": requested_at,
            "completed_at": utc_now(),
            "progress_message": result.message,
            "payload": redact_payload(payload),
        }
    )
    write_action_status_by_id(action_id, status_payload)
    write_action_audit(status_payload)
    if result.action_type in {"analyze_earnings_date", "post_event_earnings_recheck", "run_earnings"}:
        write_earnings_action_audit(
            {
                **status_payload,
                "selected_date": payload.get("earnings_date"),
                "session": payload.get("earnings_session") or payload.get("session"),
                "source": payload.get("earnings_calendar_source") or payload.get("source"),
                "risk_mode": payload.get("earnings_risk_mode") or payload.get("risk_mode"),
                "production_endpoint_used": False,
                "live_orders_placed": 0,
            }
        )


def _write_preview_manifest_from_latest(action_id: str, action_type: str, payload: dict[str, Any], *, dry_run: bool) -> dict[str, Any]:
    preview_id = f"preview-{uuid.uuid4().hex[:12]}"
    execution_mode = "sandbox_sell_preview" if action_type == "sandbox_sell_preview" else "sandbox_preview"
    target = int(payload.get("target_orders") or len(payload.get("tickers") or []) or 0 or 5)
    symbols: list[str] = []
    quantities: dict[str, int] = {}
    prices: dict[str, float] = {}
    tickets_previewed = 0
    warnings: list[str] = []
    errors: list[str] = []

    if action_type == "sandbox_sell_preview":
        symbols = list(payload.get("tickers") or [])
        quantities = {ticker: int(payload.get("quantity") or 1) for ticker in symbols}
        tickets_previewed = len(symbols)
    elif EXECUTION_FILL_JSON.exists() and not dry_run:
        try:
            fill = json.loads(EXECUTION_FILL_JSON.read_text(encoding="utf-8"))
            tickets = fill.get("tickets_for_broker") or fill.get("tickets") or []
            if isinstance(tickets, list):
                for ticket in tickets:
                    if not isinstance(ticket, dict):
                        continue
                    ticker = str(ticket.get("ticker") or ticket.get("symbol") or "").upper()
                    if not ticker:
                        continue
                    symbols.append(ticker)
                    quantities[ticker] = int(ticket.get("quantity") or payload.get("quantity") or 10)
                    try:
                        prices[ticker] = float(ticket.get("limit_price") or ticket.get("current_price") or 0)
                    except Exception:
                        prices[ticker] = 0.0
                tickets_previewed = len(symbols)
        except Exception as exc:
            errors.append(f"Could not read execution fill tickets: {exc}")
    else:
        warnings.append("Preview manifest was created in dry-run mode without execution tickets.")

    if not symbols and action_type == "sandbox_preview":
        warnings.append("No preview ticket symbols were available from latest execution fill output.")
    ticket_hash = _ticket_hash(symbols, quantities, prices)
    now = datetime.now(timezone.utc).replace(microsecond=0)
    manifest = DashboardPreviewManifest(
        dashboard_preview_id=preview_id,
        action_id=action_id,
        generated_at=now.isoformat().replace("+00:00", "Z"),
        expires_at=(now + timedelta(minutes=30)).isoformat().replace("+00:00", "Z"),
        execution_mode=execution_mode,
        target_order_count=target,
        tickets_previewed=tickets_previewed,
        ticket_hash=ticket_hash,
        ticket_symbols=symbols,
        quantities=quantities,
        limit_prices=prices,
        execution_fill_report_path=str(EXECUTION_FILL_HTML),
        sandbox_preview_report_path=str(SANDBOX_SELL_HTML if action_type == "sandbox_sell_preview" else SANDBOX_ORDERS_HTML),
        production_endpoint_used=False,
        live_orders_placed=0,
        place_allowed=False,
        place_bridge_available=False,
        warnings=warnings + ["Dashboard placement is blocked until a safe place-from-preview bridge consumes this exact manifest."],
        errors=errors,
    ).to_dict()
    write_preview_manifest(manifest)
    return manifest


def _ticket_hash(symbols: list[str], quantities: dict[str, int], prices: dict[str, float]) -> str:
    payload = {"symbols": symbols, "quantities": quantities, "limit_prices": prices}
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def _refresh_dashboard_artifacts(config: DashboardActionRunnerConfig) -> None:
    try:
        from .dashboard_renderer import generate_dashboard

        generate_dashboard(
            data_mode="real_artifacts",
            dashboard_actions_enabled=bool(config.dashboard_actions_enabled),
            dashboard_action_token=str(config.dashboard_action_token or ""),
        )
    except Exception:
        args = [sys.executable, "-m", "projects.alphahunter.dashboard.qavorel_dashboard", "--generate", "--real-artifacts"]
        if config.dashboard_actions_enabled:
            args.append("--dashboard-actions-enabled")
        subprocess.run(args, capture_output=True, text=True, timeout=120)


def _default_output_paths(action_type: str) -> dict[str, str]:
    common = {
        "action_status": "projects/alphahunter/output/dashboard/actions/latest_dashboard_action_status.json",
        "action_audit": "projects/alphahunter/output/dashboard/actions/latest_dashboard_action_audit.html",
    }
    mapping = {
        "analyze_ticker": {"ticker_analysis": str(TICKER_ANALYSIS_HTML), "ticker_analysis_quality": str(TICKER_ANALYSIS_QUALITY_HTML)},
        "run_research": {"digest": "projects/alphahunter/output/automation/digests/latest_email_digest.html"},
        "run_earnings": {"earnings": "projects/alphahunter/output/data/earnings_calendar/latest_earnings_candidates.html"},
        "analyze_earnings_date": {"earnings": "projects/alphahunter/output/data/earnings_calendar/latest_earnings_candidates.html", "earnings_workbench": "projects/alphahunter/output/dashboard/earnings/latest_earnings_dashboard_state.html"},
        "post_event_earnings_recheck": {"earnings": "projects/alphahunter/output/data/earnings_calendar/latest_earnings_candidates.html", "earnings_workbench": "projects/alphahunter/output/dashboard/earnings/latest_earnings_dashboard_state.html"},
        "refresh_home_data": {"home_refresh": "projects/alphahunter/output/dashboard/home_refresh/latest_home_refresh_status.html", "market_pulse": "projects/alphahunter/output/nightly/market_pulse/latest_market_pulse.html"},
        "refresh_market_data": {"market_pulse": "projects/alphahunter/output/nightly/market_pulse/latest_market_pulse.html"},
        "refresh_market_news": {"market_pulse": "projects/alphahunter/output/nightly/market_pulse/latest_market_pulse.html"},
        "refresh_sp500_news": {"market_pulse": "projects/alphahunter/output/nightly/market_pulse/latest_market_pulse.html"},
        "refresh_sector_news": {"market_pulse": "projects/alphahunter/output/nightly/market_pulse/latest_market_pulse.html"},
        "refresh_market_movers": {"market_pulse": "projects/alphahunter/output/nightly/market_pulse/latest_market_pulse.html"},
        "refresh_market_losers": {"market_pulse": "projects/alphahunter/output/nightly/market_pulse/latest_market_pulse.html"},
        "refresh_spy_quote": {"market_pulse": "projects/alphahunter/output/nightly/market_pulse/latest_market_pulse.html"},
        "refresh_sandbox_pl": {"portfolio": "projects/alphahunter/output/trading/sandbox_paper/latest_portfolio_attribution.html"},
        "refresh_sentiment": {"market_sentiment": "projects/alphahunter/output/nightly/sentiment/latest_market_sentiment.html"},
        "refresh_portfolio": {"portfolio": "projects/alphahunter/output/trading/sandbox_paper/latest_portfolio_attribution.html"},
        "run_sentiment": {"market_sentiment": "projects/alphahunter/output/nightly/sentiment/latest_market_sentiment.html"},
        "run_profile_doctor": {"profile_doctor": "projects/alphahunter/output/automation/smart_profiles/latest_profile_doctor.html"},
        "run_reliability_check": {"reliability": "projects/alphahunter/output/reliability/latest_reliability_dashboard.html"},
        "refresh_dashboard": {"dashboard": "projects/alphahunter/output/dashboard/latest_dashboard.html"},
        "sandbox_preview": {"execution_fill": str(EXECUTION_FILL_HTML), "preview_manifest": str(DASHBOARD_ACTION_MANIFEST_JSON)},
        "sandbox_sell_preview": {"sandbox_sell": str(SANDBOX_SELL_HTML), "preview_manifest": str(DASHBOARD_ACTION_MANIFEST_JSON)},
        "production_preview": {"production_preview": str(PRODUCTION_PREVIEW_HTML)},
        "live_canary_dry_run": {"live_canary": str(LIVE_CANARY_HTML)},
        "etrade_fix_connection": {"broker_connection": "projects/alphahunter/output/dashboard/broker/latest_broker_connection_state.html", "oauth_audit": "projects/alphahunter/output/dashboard/broker/latest_etrade_oauth_audit.html"},
        "etrade_renew_token": {"broker_connection": "projects/alphahunter/output/dashboard/broker/latest_broker_connection_state.html", "smoke_test": "projects/alphahunter/output/dashboard/broker/latest_etrade_smoke_test.html"},
        "etrade_start_manual_oauth_login": {"oauth_flow": "projects/alphahunter/output/dashboard/broker/latest_etrade_oauth_flow.html"},
        "etrade_submit_oauth_verifier": {"oauth_flow": "projects/alphahunter/output/dashboard/broker/latest_etrade_oauth_flow.html", "smoke_test": "projects/alphahunter/output/dashboard/broker/latest_etrade_smoke_test.html"},
        "etrade_list_accounts": {"account_selection": "projects/alphahunter/output/dashboard/broker/latest_etrade_account_selection.html"},
        "etrade_select_account": {"account_selection": "projects/alphahunter/output/dashboard/broker/latest_etrade_account_selection.html", "smoke_test": "projects/alphahunter/output/dashboard/broker/latest_etrade_smoke_test.html"},
        "etrade_test_quote": {"smoke_test": "projects/alphahunter/output/dashboard/broker/latest_etrade_smoke_test.html"},
        "etrade_cancel_oauth_flow": {"oauth_flow": "projects/alphahunter/output/dashboard/broker/latest_etrade_oauth_flow.html"},
        "etrade_revoke_token": {"oauth_flow": "projects/alphahunter/output/dashboard/broker/latest_etrade_oauth_flow.html"},
    }
    return {**common, **mapping.get(action_type, {})}


def _period(value: Any) -> str:
    text = str(value or "1y").lower()
    return text if text in {"6mo", "1y", "2y", "5y"} else "1y"


def _interval(value: Any) -> str:
    text = str(value or "1d").lower()
    return text if text in {"1d", "1h", "30m", "15m"} else "1d"
