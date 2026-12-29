"""Implementation for the Qavorel pre-market automation CLI."""

from __future__ import annotations

import argparse
import json
import os
import shlex
import sys
import time
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import (
    CORE_50_NAME,
    MARKET_BRIEF_NAME,
    PRODUCT_BRAND,
    RESEARCH_PLANS_NAME,
    brand_text,
)
from projects.alphahunter.branding.brand_migration import env_bool as brand_env_bool, get_env

from .automation_config import DEFAULT_CONFIG_PATH, load_config, resolve_path
from .automation_log import write_automation_log
from .command_runner import run_command
from .digest.email_digest_integration import build_email_digest, digest_log_fields
from .digest.digest_config import load_digest_config
from .digest.email_attachments import (
    attachment_paths_from_manifest,
    build_attachment_manifest,
    inject_attachment_manifest_into_html,
    inject_attachment_manifest_into_text,
    inline_image_paths_from_manifest,
)
from .digest.email_readability_quality import run_email_readability_quality
from .email_system.email_cards import failure_card
from .email_system.email_contract import build_contract
from .email_system.email_context import report_status_from_payload
from .email_system.email_types import EmailSection
from .email_templates import failure_subject, render_failure_email, render_success_email, render_test_email, success_subject
from .emailer import Emailer
from .trading_calendar import should_run_today
from .types import AutomationLog
from projects.alphahunter.reporting.report_copy_quality import run_report_copy_quality
from projects.alphahunter.nightly.core_watchlist.core_watchlist_integration import run_sp500_nightly_outputs, run_sp500_top5
from projects.alphahunter.nightly.news_catalysts.news_config import config_from_args
from projects.alphahunter.nightly.providers.provider_registry import load_provider_config
from projects.alphahunter.nightly.selection.selection_mode import normalize_selection_mode, selection_mode_for_provider_mode
from projects.alphahunter.providers.etrade_market_data_provider import write_provider_usage, write_quote_provider_routing
from projects.alphahunter.ops.ops_integration import (
    configure_ops_context,
    finalize_ops_run,
    maybe_acquire_lock,
    run_clear_stale_lock,
    run_health_check_only,
    run_log_rotation,
)
from projects.alphahunter.ops.statuses import SUCCESS_STATUSES
from projects.alphahunter.automation.smart_profiles.profile_registry import list_profiles
from projects.alphahunter.automation.smart_profiles.profile_renderer import (
    print_profile_plan,
    write_profile_quality,
    write_profile_resolution,
)
from projects.alphahunter.automation.smart_profiles.profile_resolver import resolve_smart_profile
from projects.alphahunter.automation.smart_profiles.profile_preflight import run_profile_doctor, run_profile_preflight, write_profile_failure


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Qavorel pre-market scanner automation.")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG_PATH))
    parser.add_argument("--smart-profile")
    parser.add_argument("--ticker")
    parser.add_argument("--analyze-ticker")
    parser.add_argument("--ticker-analysis", dest="ticker_analysis_symbol")
    parser.add_argument("--ticker-analysis-period", default="1y", choices=["6mo", "1y", "2y", "5y"])
    parser.add_argument("--ticker-analysis-interval", default="1d", choices=["1d", "1h", "30m", "15m"])
    parser.add_argument("--ticker-analysis-email", action="store_true")
    parser.add_argument("--send-ticker-analysis-email", action="store_true")
    parser.add_argument("--ticker-analysis-output-only", action="store_true")
    parser.add_argument("--ticker-analysis-chart-pack", action="store_true")
    parser.add_argument("--ticker-analysis-no-charts", action="store_true")
    parser.add_argument("--ticker-analysis-full", action="store_true")
    parser.add_argument("--ticker-analysis-compact", action="store_true")
    parser.add_argument("--ticker-analysis-provider", default="auto", choices=["auto", "etrade", "yfinance", "fmp", "local-cache"])
    parser.add_argument("--ticker-analysis-allow-stale-cache", action="store_true")
    parser.add_argument("--ticker-analysis-seed-price", type=float)
    parser.add_argument("--ticker-analysis-no-fundamentals", action="store_true")
    parser.add_argument("--ticker-analysis-no-news", action="store_true")
    parser.add_argument("--ticker-analysis-attach-tearsheet", action="store_true")
    parser.add_argument("--ticker-analysis-attach-pdf", action="store_true")
    parser.add_argument("--ticker-analysis-attach-html", action="store_true")
    parser.add_argument("--ticker-analysis-attach-zip", action="store_true")
    parser.add_argument("--ticker-analysis-attach-json", action="store_true")
    parser.add_argument("--ticker-analysis-full-attachments", action="store_true")
    parser.add_argument("--ticker-analysis-no-attachments", action="store_true")
    parser.add_argument("--ticker-analysis-inline-tearsheet", action="store_true")
    parser.add_argument("--disable-decision-semantics", action="store_true")
    parser.add_argument("--semantics-output-only", action="store_true")
    parser.add_argument("--allow-structural-stop-for-research-only", action="store_true")
    parser.add_argument("--allow-sandbox-with-structural-stop", action="store_true")
    parser.add_argument("--allow-sandbox-with-post-event-risk", action="store_true")
    parser.add_argument("--list-smart-profiles", action="store_true")
    parser.add_argument("--explain-profile", action="store_true")
    parser.add_argument("--profile-dry-run", action="store_true")
    parser.add_argument("--profile-config")
    parser.add_argument("--profile-override", action="append", default=[])
    parser.add_argument("--profile-doctor", action="store_true")
    parser.add_argument("--reliability-check", action="store_true")
    parser.add_argument("--open-dashboard", action="store_true")
    parser.add_argument("--dashboard-real-artifacts", action="store_true")
    parser.add_argument("--dashboard-mock-data", action="store_true")
    parser.add_argument("--dashboard-serve", action="store_true")
    parser.add_argument("--dashboard-port", type=int, default=8766)
    parser.add_argument("--dashboard-screenshot", action="store_true")
    parser.add_argument("--dashboard-contact-sheet", action="store_true")
    parser.add_argument("--dashboard-actions-enabled", action="store_true")
    parser.add_argument("--dashboard-action-timeout-minutes", type=int, default=60)
    parser.add_argument("--dashboard-max-concurrent-analysis-actions", type=int, default=1)
    parser.add_argument("--dashboard-broker-action-lock", action="store_true", default=True)
    parser.add_argument("--dashboard-action-dry-run", action="store_true")
    parser.add_argument("--dashboard-open-after-action", action="store_true")
    parser.add_argument("--dashboard-auto-refresh-after-action", action="store_true", default=True)
    parser.add_argument("--dashboard-dependency-doctor", action="store_true")
    parser.add_argument("--broker-setup-production", action="store_true")
    parser.add_argument("--broker-reauth-production", action="store_true")
    parser.add_argument("--broker-verifier")
    parser.add_argument("--include-preview-smoke-test", action="store_true")
    parser.add_argument("--use-local-callback", action="store_true")
    parser.add_argument("--callback-port", type=int, default=8765)
    parser.add_argument("--callback-status", action="store_true")
    parser.add_argument("--live-readiness-check", action="store_true")
    parser.add_argument("--live-promotion-check", action="store_true")
    parser.add_argument("--confirm-production-preview", action="store_true")
    parser.add_argument("--confirm-live-canary", action="store_true")
    parser.add_argument("--confirm-live-place", action="store_true")
    parser.add_argument("--production-preview-only", action="store_true")
    parser.add_argument("--send-production-preview-email", action="store_true")
    parser.add_argument("--production-preview-max-previews", type=int)
    parser.add_argument("--prod-preview-source", choices=["fresh-run-ready-now", "latest-ready-now"], default="fresh-run-ready-now")
    parser.add_argument("--prod-preview-max-candidates", type=int, default=1)
    parser.add_argument("--prod-preview-quantity", type=int, default=1)
    parser.add_argument("--prod-preview-symbol")
    parser.add_argument("--prod-preview-from-latest", action="store_true")
    parser.add_argument("--prod-preview-no-email", action="store_true")
    parser.add_argument("--production-preview-profile", default="prod-preview-1")
    parser.add_argument("--production-preview-drill", action="store_true")
    parser.add_argument("--live-canary-dry-run", action="store_true")
    parser.add_argument("--allow-prod-preview-with-news-unavailable", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--test-email", action="store_true")
    parser.add_argument("--skip-email", action="store_true")
    parser.add_argument("--print-report", action="store_true")
    parser.add_argument("--preview-digest", action="store_true")
    parser.add_argument("--preview-email-only", action="store_true")
    parser.add_argument("--preview-interactive-report", action="store_true")
    parser.add_argument("--digest-config")
    parser.add_argument("--disable-html-digest", action="store_true")
    parser.add_argument("--plain-text-email", action="store_true")
    parser.add_argument("--send-digest-test", action="store_true")
    parser.add_argument("--directional-signals", action="store_true")
    parser.add_argument("--include-directional-signals-in-email", action="store_true")
    parser.add_argument("--core-watchlist", action="store_true")
    parser.add_argument("--sp500", action="store_true")
    parser.add_argument("--sp500-top5", action="store_true")
    parser.add_argument("--sp500-top-n", type=int, default=5)
    parser.add_argument("--nightly-sp500", "--smart-sp500", "--sp500-nightly", "--sp500-daily", action="store_true", dest="nightly_sp500")
    parser.add_argument("--sp500-top-movers", type=int)
    parser.add_argument("--sp500-top-picks", type=int)
    parser.add_argument("--emerging-leaders", action="store_true")
    parser.add_argument("--disable-emerging-leaders", action="store_true")
    parser.add_argument("--emerging-leaders-only", action="store_true")
    parser.add_argument("--emerging-top-n", type=int)
    parser.add_argument("--emerging-universe", choices=["market", "sp500", "core50", "all"])
    parser.add_argument("--watchlist", help="Comma-separated tickers that restrict candidate selection.")
    parser.add_argument("--watchlist-file", help="Path to a watchlist file with one ticker per line or a ticker column.")
    parser.add_argument("--emerging-require-complete-plan", action="store_true")
    parser.add_argument("--emerging-allow-watch-stage", action="store_true")
    parser.add_argument("--sp500-full", action="store_true")
    parser.add_argument("--core-watchlist-full", action="store_true")
    parser.add_argument("--core-watchlist-config")
    parser.add_argument("--core-watchlist-size", type=int)
    parser.add_argument("--rebuild-core-watchlist", action="store_true")
    parser.add_argument("--health-check-only", action="store_true")
    parser.add_argument("--ops-config")
    parser.add_argument("--disable-ops-monitoring", action="store_true")
    parser.add_argument("--ignore-lock", action="store_true")
    parser.add_argument("--clear-stale-lock", action="store_true")
    parser.add_argument("--rotate-logs", action="store_true")
    parser.add_argument("--no-failure-email", action="store_true")
    parser.add_argument("--report-copy-check", action="store_true")
    parser.add_argument("--strict-report-copy-check", action="store_true")
    parser.add_argument("--technical-indicators", action="store_true")
    parser.add_argument("--research-plans", action="store_true")
    parser.add_argument("--provider-mode", choices=["live", "cache-first", "cache-only", "local-outputs-only", "yfinance-only", "fmp-live"])
    parser.add_argument("--selection-mode", choices=["live-first", "cache-first", "latest-only"])
    parser.add_argument("--allow-repeat-picks", action="store_true")
    parser.add_argument("--no-repeat-picks", action="store_true")
    parser.add_argument("--repeat-cooldown-days", type=int)
    parser.add_argument("--repeat-penalty", type=float)
    parser.add_argument("--require-live-selection-sources", action="store_true")
    parser.add_argument("--market-sentiment", dest="market_sentiment", action="store_true", default=True)
    parser.add_argument("--disable-market-sentiment", action="store_true")
    parser.add_argument("--sector-sentiment", dest="sector_sentiment", action="store_true", default=True)
    parser.add_argument("--disable-sector-sentiment", action="store_true")
    parser.add_argument("--sentiment-risk-mode", default="normal", choices=["conservative", "normal", "aggressive"])
    parser.add_argument("--require-market-sentiment-for-sandbox", action="store_true")
    parser.add_argument("--require-sector-sentiment-for-sandbox", action="store_true")
    parser.add_argument("--require-fresh-sentiment-for-sandbox", action="store_true")
    parser.add_argument("--allow-sandbox-in-risk-off", action="store_true")
    parser.add_argument("--allow-sandbox-in-sector-headwind", action="store_true")
    parser.add_argument("--allow-preview-in-risk-off", action="store_true")
    parser.add_argument("--sentiment-output-only", action="store_true")
    parser.add_argument("--sentiment-provider", default="auto", choices=["auto", "etrade", "yfinance", "fmp", "local-cache"])
    parser.add_argument("--sentiment-max-provider-calls", type=int)
    parser.add_argument("--max-runtime-minutes", type=float)
    parser.add_argument("--provider-timeout-seconds", type=int)
    parser.add_argument("--max-fmp-calls", type=int)
    parser.add_argument("--market-data-primary", choices=["etrade", "yfinance", "fmp", "auto"], default="auto")
    parser.add_argument("--etrade-market-data", action="store_true")
    parser.add_argument("--disable-etrade-market-data", action="store_true")
    parser.add_argument("--etrade-quote-env", choices=["production", "sandbox"], default="production")
    parser.add_argument("--etrade-quote-detail", choices=["ALL", "FUNDAMENTAL", "INTRADAY", "WEEK_52"], default="ALL")
    parser.add_argument("--etrade-require-earnings-date", action="store_true")
    parser.add_argument("--etrade-quote-batch-size", type=int, default=25)
    parser.add_argument("--max-etrade-quote-calls", type=int, default=40)
    parser.add_argument("--require-realtime-quotes", action="store_true")
    parser.add_argument("--allow-delayed-quotes-for-analysis", action="store_true")
    parser.add_argument("--block-sandbox-if-delayed-quote", action="store_true")
    parser.add_argument("--quote-provider-diagnostics", action="store_true")
    parser.add_argument("--progress", action="store_true")
    parser.add_argument("--verbose-provider", action="store_true")
    parser.add_argument("--use-latest-on-scanner-failure", action="store_true")
    parser.add_argument("--send-stale-report-on-failure", action="store_true")
    parser.add_argument("--skip-scanner-use-latest", action="store_true")
    parser.add_argument("--allow-unstable-fmp", action="store_true")
    parser.add_argument("--attach-reports", action="store_true")
    parser.add_argument("--attach-interactive-report", action="store_true")
    parser.add_argument("--attach-markdown-report", action="store_true")
    parser.add_argument("--attach-json-summary", action="store_true")
    parser.add_argument("--no-report-attachments", action="store_true")
    parser.add_argument("--legacy-markdown-reports", action="store_true")
    parser.add_argument("--html-reports-only", action="store_true")
    parser.add_argument("--email-compact", action="store_true")
    parser.add_argument("--email-standard", action="store_true")
    parser.add_argument("--email-full", action="store_true")
    parser.add_argument("--include-not-ready-full-cards", action="store_true")
    parser.add_argument("--sp500-ready-count", type=int)
    parser.add_argument("--emerging-ready-count", type=int)
    parser.add_argument("--market-ready-count", type=int)
    parser.add_argument("--sp500-setup-count", type=int)
    parser.add_argument("--sp500-mover-count", type=int)
    parser.add_argument("--mover-count", type=int)
    parser.add_argument("--emerging-count", type=int)
    parser.add_argument("--market-setup-count", type=int)
    parser.add_argument("--require-ready-counts", action="store_true")
    parser.add_argument("--allow-partial-ready-email", action="store_true")
    parser.add_argument("--send-readiness-failure-alert", action="store_true")
    parser.add_argument("--include-readiness-diagnostics-in-alert", action="store_true")
    parser.add_argument("--fill-requested-counts", action="store_true")
    parser.add_argument("--disable-fill-requested-counts", action="store_true")
    parser.add_argument("--allow-partial-email", action="store_true")
    parser.add_argument("--allow-partial-execution-batch", action="store_true")
    parser.add_argument("--allow-partial-preview-batch", action="store_true")
    parser.add_argument("--require-full-execution-batch", action="store_true", help="Require a full sandbox batch; disable the default partial-batch release.")
    parser.add_argument("--allow-unscored-fallback-pools", action="store_true", help="Opt in to raw unscored saved-file fallback pools during execution fill.")
    parser.add_argument("--send-fill-failure-alert", action="store_true")
    parser.add_argument("--include-fill-diagnostics-in-alert", action="store_true")
    parser.add_argument("--continue-until-filled", action="store_true")
    parser.add_argument("--fill-hard-timeout-minutes", type=int)
    parser.add_argument("--fill-max-total-candidates", type=int)
    parser.add_argument("--fill-max-provider-calls", type=int)
    parser.add_argument("--require-news-for-analysis", action="store_true")
    parser.add_argument("--fill-mode", choices=["research", "sandbox", "both"], default="research")
    parser.add_argument("--seed-gainer-tickers")
    parser.add_argument("--disable-live-gainers", action="store_true")
    parser.add_argument("--max-live-gainer-provider-calls", type=int)
    parser.add_argument("--news-catalyst-check", action="store_true")
    parser.add_argument("--disable-news-catalyst-check", action="store_true")
    parser.add_argument("--news-provider", default="auto", choices=["auto", "marketaux", "fmp", "finnhub", "alpha-vantage", "alpha_vantage", "local-cache"])
    parser.add_argument("--news-lookback-hours", type=int, default=72)
    parser.add_argument("--max-news-calls", type=int, default=25)
    parser.add_argument("--marketaux-news", action="store_true")
    parser.add_argument("--disable-marketaux-news", action="store_true")
    parser.add_argument("--marketaux-limit", type=int, default=3)
    parser.add_argument("--marketaux-batch-symbols", action="store_true")
    parser.add_argument("--marketaux-batch-size", type=int, default=5)
    parser.add_argument("--force-marketaux-news-call", action="store_true")
    parser.add_argument("--require-news-for-sandbox", action="store_true", default=True)
    parser.add_argument("--allow-sandbox-with-news-unavailable", action="store_true")
    parser.add_argument("--allow-sandbox-with-severe-negative-news", action="store_true")
    parser.add_argument("--include-news-in-email", action="store_true", default=True)
    parser.add_argument("--news-risk-mode", default="conservative", choices=["conservative", "normal", "aggressive"])
    parser.add_argument("--news-output-only", action="store_true")
    parser.add_argument("--earnings-calendar-source", default="nasdaq", choices=["nasdaq", "fmp", "local-cache"])
    parser.add_argument("--earnings-date")
    parser.add_argument("--earnings-session", default="all", choices=["premarket", "afterhours", "unknown", "all"])
    parser.add_argument("--earnings-top-n", type=int, default=25)
    parser.add_argument("--earnings-min-dollar-volume", type=float, default=10_000_000)
    parser.add_argument("--earnings-skip-low-price", action="store_true")
    parser.add_argument("--earnings-no-hold-through-event", action="store_true")
    parser.add_argument("--earnings-risk-mode", default="conservative", choices=["conservative", "normal", "aggressive"])
    parser.add_argument("--earnings-merge-with-sp500", action="store_true")
    parser.add_argument("--earnings-analysis-only", action="store_true")
    parser.add_argument("--earnings-allow-sandbox-paper", action="store_true")
    parser.add_argument("--earnings-include-unknown-time", action="store_true")
    parser.add_argument("--earnings-min-price", type=float, default=5)
    parser.add_argument("--earnings-max-spread-bps", type=float)
    parser.add_argument("--earnings-seed-tickers")
    parser.add_argument("--earnings-output-only", action="store_true")
    parser.add_argument("--earnings-provider-verify", action="store_true")
    parser.add_argument("--earnings-provider-verify-date")
    parser.add_argument("--earnings-provider-verify-source", default="all", choices=["nasdaq", "fmp", "all"])
    parser.add_argument("--earnings-provider-verify-max-calls", type=int, default=1)
    parser.add_argument("--earnings-provider-verify-save-raw", action="store_true")
    parser.add_argument("--earnings-provider-verify-no-email", action="store_true")
    parser.add_argument("--sandbox-paper-ready-now", action="store_true")
    parser.add_argument("--sandbox-paper-quantity", type=int, default=None, help="Optional fixed share quantity. Omit to use risk-based sizing.")
    parser.add_argument("--sandbox-paper-max-orders", type=int)
    parser.add_argument("--sandbox-paper-preview-only", action="store_true")
    parser.add_argument("--sandbox-paper-exclude-existing-positions", action="store_true")
    parser.add_argument("--confirm-sandbox-batch-place", action="store_true")
    parser.add_argument("--send-sandbox-order-email", action="store_true")
    parser.add_argument("--cancel-sandbox-orders-after-place", action="store_true")
    parser.add_argument("--sandbox-paper-source", choices=["latest-ready-now", "fresh-run-ready-now"], default="fresh-run-ready-now")
    parser.add_argument("--sandbox-paper-sections", default="sp500,emerging,market")
    parser.add_argument("--sandbox-paper-list-orders", action="store_true")
    parser.add_argument("--sandbox-paper-list-positions", action="store_true")
    parser.add_argument("--sandbox-paper-portfolio-performance", action="store_true")
    parser.add_argument("--sandbox-paper-portfolio-attribution", action="store_true")
    parser.add_argument("--sandbox-paper-learning-report", action="store_true")
    parser.add_argument("--sandbox-paper-refresh-outcomes", action="store_true")
    parser.add_argument("--sandbox-paper-sell")
    parser.add_argument("--sandbox-paper-sell-all", action="store_true")
    parser.add_argument("--sandbox-paper-sell-quantity", type=int)
    parser.add_argument("--sandbox-paper-sell-percent", type=float)
    parser.add_argument("--sandbox-paper-sell-source", choices=["local-ledger", "broker-orders", "broker-portfolio", "reconciled"], default="local-ledger")
    parser.add_argument("--sandbox-paper-sell-limit-source", choices=["current-price", "bid", "last", "manual"], default="current-price")
    parser.add_argument("--sandbox-paper-sell-limit-price", type=float)
    parser.add_argument("--sandbox-paper-sell-preview-only", action="store_true")
    parser.add_argument("--confirm-sandbox-sell", action="store_true")
    parser.add_argument("--send-sandbox-sell-email", action="store_true")
    parser.add_argument("--cancel-sandbox-sell-after-place", action="store_true")
    parser.add_argument("--finnhub-paper-ready-now", action="store_true")
    parser.add_argument("--finnhub-paper-max-orders", type=int)
    parser.add_argument("--finnhub-paper-quantity", type=int, default=None)
    parser.add_argument("--finnhub-paper-refresh", action="store_true")
    parser.add_argument("--finnhub-paper-performance", action="store_true")
    parser.add_argument("--finnhub-paper-close")
    parser.add_argument("--finnhub-paper-close-all", action="store_true")
    parser.add_argument("--finnhub-paper-slippage-bps", type=float)
    parser.add_argument("--smart-nightly-config")
    parser.set_defaults(
        earnings_skip_low_price=True,
        earnings_no_hold_through_event=True,
        earnings_analysis_only=True,
        earnings_provider_verify_save_raw=True,
        earnings_provider_verify_no_email=True,
        allow_delayed_quotes_for_analysis=True,
    )
    args = parser.parse_args(argv)
    raw_cli_argv = argv if argv is not None else sys.argv[1:]
    args._provider_mode_explicit = _option_explicit(raw_cli_argv, "--provider-mode")
    args._selection_mode_explicit = _option_explicit(raw_cli_argv, "--selection-mode")
    args._attach_reports_explicit = _option_explicit(raw_cli_argv, "--attach-reports")
    args._no_report_attachments_explicit = _option_explicit(raw_cli_argv, "--no-report-attachments")

    if args.list_smart_profiles:
        _print_smart_profile_list()
        return 0
    if args.explain_profile and not args.smart_profile:
        parser.error("--explain-profile requires --smart-profile")

    raw_profile_argv = raw_cli_argv
    profile_resolution = resolve_smart_profile(args, raw_argv=raw_profile_argv)
    if args._attach_reports_explicit and not args._no_report_attachments_explicit:
        args.attach_reports = True
        args.no_report_attachments = False
        if profile_resolution is not None:
            profile_resolution.expanded_flags["attach_reports"] = True
            profile_resolution.expanded_flags["no_report_attachments"] = False
            profile_resolution.user_overrides["attach_reports"] = True
            profile_resolution.user_overrides["no_report_attachments"] = False
    if profile_resolution is not None:
        write_profile_resolution(profile_resolution)
        write_profile_quality(profile_resolution)
        print_profile_plan(profile_resolution)
        if profile_resolution.errors:
            try:
                from projects.alphahunter.broker.broker_audit import write_audit_event

                if profile_resolution.live_locked:
                    write_audit_event("live_profile_locked", environment="production", status="blocked", message=profile_resolution.profile.lock_reason)
                if profile_resolution.execution_mode == "production_preview":
                    write_audit_event("production_place_blocked_by_profile", environment="production", status="blocked")
            except Exception:
                pass
            write_profile_failure(
                {
                    "profile": profile_resolution.selected_profile,
                    "failed_stage": "profile_resolution",
                    "why_failed": profile_resolution.errors,
                    "provider_call_occurred": False,
                    "broker_call_occurred": False,
                    "preview_occurred": False,
                    "place_occurred": False,
                    "next_command": "python3 -m projects.alphahunter.automation.run_premarket --profile-doctor",
                }
            )
        if args.explain_profile or args.profile_dry_run:
            return 0 if not profile_resolution.errors else 2
        if profile_resolution.errors:
            return 2
    if args.profile_doctor:
        doctor = run_profile_doctor()
        print(f"Profile doctor: {doctor.get('status')}")
        print("Doctor report: projects/alphahunter/output/automation/smart_profiles/latest_profile_doctor.html")
        return 0 if not doctor.get("errors") else 2
    if args.reliability_check:
        from projects.alphahunter.local_ops.reliability_check import run_reliability_check

        payload = run_reliability_check(all_checks=True)
        print(f"Reliability status: {payload.get('status')}")
        print("Reliability dashboard: projects/alphahunter/output/reliability/latest_reliability_dashboard.html")
        return 0 if payload.get("status") in {"passed", "warnings"} else 2
    if bool(getattr(args, "open_dashboard", False)) or bool(getattr(args, "dashboard_real_artifacts", False)) or bool(getattr(args, "dashboard_mock_data", False)) or bool(getattr(args, "dashboard_serve", False)) or bool(getattr(args, "dashboard_dependency_doctor", False)):
        from projects.alphahunter.dashboard.qavorel_dashboard import main as dashboard_main

        if bool(getattr(args, "dashboard_dependency_doctor", False)):
            return dashboard_main(["--dashboard-dependency-doctor", "--port", str(int(getattr(args, "dashboard_port", 8766) or 8766))])
        dashboard_args = ["--generate"]
        dashboard_args.append("--mock-data" if bool(getattr(args, "dashboard_mock_data", False)) else "--real-artifacts")
        if bool(getattr(args, "dashboard_serve", False)):
            dashboard_args.append("--serve")
        if bool(getattr(args, "open_dashboard", False)):
            dashboard_args.append("--open")
        if bool(getattr(args, "dashboard_screenshot", False)):
            dashboard_args.append("--screenshot")
        if bool(getattr(args, "dashboard_contact_sheet", False)):
            dashboard_args.append("--contact-sheet")
        if bool(getattr(args, "dashboard_actions_enabled", False)):
            dashboard_args.append("--dashboard-actions-enabled")
        if bool(getattr(args, "dashboard_action_dry_run", False)):
            dashboard_args.append("--dashboard-action-dry-run")
        dashboard_args.extend(["--dashboard-action-timeout-minutes", str(int(getattr(args, "dashboard_action_timeout_minutes", 60) or 60))])
        dashboard_args.extend(["--dashboard-max-concurrent-analysis-actions", str(int(getattr(args, "dashboard_max_concurrent_analysis_actions", 1) or 1))])
        dashboard_args.extend(["--port", str(int(getattr(args, "dashboard_port", 8766) or 8766))])
        return dashboard_main(dashboard_args)
    if args.callback_status:
        from projects.alphahunter.broker.etrade.etrade_callback_status import run_callback_status

        payload = run_callback_status(callback_port=int(getattr(args, "callback_port", 8765) or 8765))
        print(f"Callback status: {payload.get('status')}")
        print("Callback report: projects/alphahunter/output/broker/etrade/auth/latest_callback_status.html")
        return 0
    if args.broker_setup_production:
        from projects.alphahunter.broker.etrade.etrade_setup_wizard import run_production_setup_wizard

        payload = run_production_setup_wizard(
            verifier=getattr(args, "broker_verifier", None),
            include_preview_smoke_test=bool(getattr(args, "include_preview_smoke_test", False)),
        )
        print(f"Production broker setup: {payload.get('status')}")
        if payload.get("_authorization_url_private"):
            print(f"Authorization URL: {payload.get('_authorization_url_private')}")
        print("Setup report: projects/alphahunter/output/broker/etrade/setup/latest_production_setup.html")
        if payload.get("next_command"):
            print(f"Next: {payload.get('next_command')}")
        return 0 if payload.get("status") not in {"failed", "blocked"} else 2
    if args.broker_reauth_production:
        from projects.alphahunter.broker.etrade.etrade_reauth_assistant import run_reauth_assistant

        payload = run_reauth_assistant(
            environment="production",
            verifier=getattr(args, "broker_verifier", None),
            use_local_callback=bool(getattr(args, "use_local_callback", False)),
            callback_port=int(getattr(args, "callback_port", 8765) or 8765),
        )
        print(f"Production broker reauth: {payload.get('status')}")
        if payload.get("_authorization_url_private"):
            print(f"Authorization URL: {payload.get('_authorization_url_private')}")
        print("Reauth report: projects/alphahunter/output/broker/etrade/auth/latest_reauth_status.html")
        if payload.get("next_command"):
            print(f"Next: {payload.get('next_command')}")
        return 0 if payload.get("status") not in {"failed", "blocked"} else 2
    if args.live_readiness_check:
        from projects.alphahunter.trading.live_readiness import run_live_readiness_check

        payload = run_live_readiness_check()
        print(f"Live readiness: {'ready' if payload.get('ready_for_live_canary') else 'not ready'}")
        print("Readiness report: projects/alphahunter/output/trading/live_readiness/latest_live_readiness.html")
        return 0
    if args.live_promotion_check:
        from projects.alphahunter.trading.live_readiness import run_live_promotion_check

        payload = run_live_promotion_check()
        print(f"Live promotion check: {payload.get('result')}")
        print("Promotion report: projects/alphahunter/output/trading/live_readiness/latest_live_promotion_check.html")
        return 0
    if bool(getattr(args, "production_preview_only", False)) and (
        bool(getattr(args, "prod_preview_from_latest", False)) or getattr(args, "prod_preview_source", None) == "latest-ready-now"
    ):
        args.skip_scanner_use_latest = True

    config = load_config(args.config)
    if profile_resolution is not None:
        config["_smart_profile_resolution"] = profile_resolution.to_dict()
        config["_run_profile"] = profile_resolution.profile.profile_name
    sp500_nightly_enabled = _apply_nightly_sp500_defaults(args, config)
    if profile_resolution is not None:
        config["_smart_profile_resolution"] = profile_resolution.to_dict()
        config["_run_profile"] = profile_resolution.profile.profile_name
    directional_signals_requested = _directional_signals_requested(args)
    provider_mode = _provider_mode_for_command(args, config)
    config["_provider_mode"] = provider_mode
    selection_mode = normalize_selection_mode(getattr(args, "selection_mode", None), provider_mode=provider_mode)
    args.selection_mode = selection_mode
    config["_selection_mode"] = selection_mode
    config["selection_mode"] = selection_mode
    config["_require_live_selection_sources"] = bool(getattr(args, "require_live_selection_sources", False))
    config["_allow_repeat_picks"] = bool(getattr(args, "allow_repeat_picks", False))
    config["_no_repeat_picks"] = bool(getattr(args, "no_repeat_picks", False))
    if getattr(args, "repeat_cooldown_days", None) is not None:
        config["_repeat_cooldown_days"] = int(args.repeat_cooldown_days)
    if getattr(args, "repeat_penalty", None) is not None:
        config["_repeat_penalty"] = float(args.repeat_penalty)
    config["selection_rotation"] = {
        "enabled": True,
        "repeat_cooldown_days": int(getattr(args, "repeat_cooldown_days", None) or 2),
        "repeat_penalty": float(getattr(args, "repeat_penalty", None) if getattr(args, "repeat_penalty", None) is not None else 15),
        "repeat_hard_suppress_without_fresh_reason": False,
        "allow_repeat_with_fresh_catalyst": True,
        "allow_repeat_with_live_mover_status": True,
        "allow_repeat_if_entry_status_changed": True,
        "allow_repeat_if_plan_repaired_today": True,
        "allow_repeat_if_still_in_active_entry_zone": True,
        "allow_repeat_if_user_allows_repeats": not bool(getattr(args, "no_repeat_picks", False)),
    }
    config["selection_quality"] = {
        "warn_on_live_mode_local_only": True,
        "fail_on_live_mode_local_only_when_strict": True,
        "require_fresh_quote_for_live_first": True,
        "current_email_section_last_in_live_first": True,
        "require_live_selection_sources": bool(getattr(args, "require_live_selection_sources", False)),
    }
    config["_market_sentiment"] = bool(getattr(args, "market_sentiment", True)) and not bool(getattr(args, "disable_market_sentiment", False))
    config["_sector_sentiment"] = bool(getattr(args, "sector_sentiment", True)) and not bool(getattr(args, "disable_sector_sentiment", False))
    config["_sentiment_risk_mode"] = str(getattr(args, "sentiment_risk_mode", None) or "normal")
    config["_require_market_sentiment_for_sandbox"] = bool(getattr(args, "require_market_sentiment_for_sandbox", False))
    config["_require_sector_sentiment_for_sandbox"] = bool(getattr(args, "require_sector_sentiment_for_sandbox", False))
    config["_require_fresh_sentiment_for_sandbox"] = bool(getattr(args, "require_fresh_sentiment_for_sandbox", False))
    config["_allow_sandbox_in_risk_off"] = bool(getattr(args, "allow_sandbox_in_risk_off", False))
    config["_allow_sandbox_in_sector_headwind"] = bool(getattr(args, "allow_sandbox_in_sector_headwind", False))
    config["_allow_preview_in_risk_off"] = bool(getattr(args, "allow_preview_in_risk_off", False))
    config["_sentiment_provider"] = str(getattr(args, "sentiment_provider", None) or "auto")
    if getattr(args, "sentiment_max_provider_calls", None) is not None:
        config["_sentiment_max_provider_calls"] = int(args.sentiment_max_provider_calls)
    config["sentiment"] = {
        "enabled_for_research": config["_market_sentiment"] or config["_sector_sentiment"],
        "enabled_for_sandbox_preview": config["_market_sentiment"] or config["_sector_sentiment"],
        "enabled_for_sandbox_place": config["_market_sentiment"] or config["_sector_sentiment"],
        "enabled_for_production_preview": config["_market_sentiment"] or config["_sector_sentiment"],
        "enabled_for_earnings": config["_market_sentiment"] or config["_sector_sentiment"],
        "enabled_for_portfolio": config["_market_sentiment"] or config["_sector_sentiment"],
        "enabled_for_live_dry_run": config["_market_sentiment"] or config["_sector_sentiment"],
        "sentiment_check_required_for_sandbox_ticket": True,
        "sentiment_check_required_for_production_preview_ticket": True,
        "sentiment_check_required_for_future_live_ticket": True,
        "fresh_sentiment_data_required_for_research": False,
        "fresh_sentiment_data_required_for_sandbox": bool(getattr(args, "require_fresh_sentiment_for_sandbox", False)),
        "fresh_sentiment_data_required_for_production_preview": False,
        "fresh_sentiment_data_required_for_future_live": True,
        "unknown_sentiment_blocks_research": False,
        "unknown_sentiment_blocks_sandbox": bool(getattr(args, "require_fresh_sentiment_for_sandbox", False) or getattr(args, "require_market_sentiment_for_sandbox", False) or getattr(args, "require_sector_sentiment_for_sandbox", False)),
        "unknown_sentiment_blocks_production_preview": False,
        "unknown_sentiment_blocks_future_live": True,
        "severe_risk_off_blocks_sandbox": True,
        "severe_risk_off_blocks_production_preview": True,
        "severe_risk_off_blocks_future_live": True,
        "sector_severe_headwind_blocks_sandbox_conservative": True,
        "sector_severe_headwind_blocks_production_preview_conservative": True,
        "sector_severe_headwind_blocks_future_live": True,
    }
    if getattr(args, "max_fmp_calls", None) is not None:
        config.setdefault("fmp_budget", {})["max_live_calls_per_run"] = int(args.max_fmp_calls)
        config.setdefault("fmp_budget", {})["enabled"] = True
    config["_max_news_calls"] = int(getattr(args, "max_news_calls", 25) or 25)
    _apply_market_data_provider_runtime(args, config, provider_mode)
    if bool(getattr(args, "production_preview_only", False)) and not bool(getattr(args, "profile_dry_run", False)):
        preview_profile = str(getattr(args, "production_preview_profile", None) or "prod-preview-1")
        preflight = run_profile_preflight(profile_name=preview_profile, execution_mode="production_preview", auto_recover=True)
        config["_production_preview_preflight"] = preflight
        if preflight.get("status") == "failed":
            write_profile_failure(
                {
                    "profile": preview_profile,
                    "failed_stage": "production_broker_preflight",
                    "failed_preflight_check": preflight.get("errors", []),
                    "why_failed": preflight.get("errors", []),
                    "provider_call_occurred": False,
                    "broker_call_occurred": bool(preflight.get("broker_call_occurred")),
                    "preview_occurred": False,
                    "place_occurred": False,
                    "next_command": preflight.get("next_command") or "python3 -m projects.alphahunter.automation.run_premarket --smart-profile broker-reauth-production",
                }
            )
            print(f"{preview_profile} failed preflight before scanner. See projects/alphahunter/output/automation/smart_profiles/latest_profile_failure.html")
            return 2
    if directional_signals_requested:
        config["scanner_command"] = _append_scanner_flag(config["scanner_command"], "--directional-signals")
    if getattr(args, "technical_indicators", False):
        config["scanner_command"] = _append_scanner_flag(config["scanner_command"], "--technical-indicators")
    if getattr(args, "research_plans", False):
        config["scanner_command"] = _append_scanner_flag(config["scanner_command"], "--research-plans")
    sp500_top5_enabled = bool(args.sp500 or args.sp500_top5)
    if sp500_top5_enabled:
        config["_sp500_top5_enabled"] = True
        config["_sp500_nightly_enabled"] = bool(sp500_nightly_enabled)
        config["_sp500_top_n"] = int(args.sp500_top_n or 5)
        config["_sp500_top_movers"] = int(args.sp500_top_movers or 5)
        config["_sp500_top_picks"] = int(args.sp500_top_picks or args.sp500_top_n or 5)
        config["_emerging_leaders_enabled"] = _emerging_enabled(args, sp500_nightly_enabled)
        config["_emerging_top_n"] = int(args.emerging_top_n or 5)
        config["_emerging_universe"] = args.emerging_universe or "market"
        config["_core_watchlist_enabled"] = True
        config["scanner_command"] = _append_scanner_flag(config["scanner_command"], "--sp500")
        if sp500_nightly_enabled:
            config["scanner_command"] = _append_scanner_flag(config["scanner_command"], "--nightly-sp500")
            config["scanner_command"] = _append_scanner_option(config["scanner_command"], "--sp500-top-movers", int(args.sp500_top_movers or 5))
            config["scanner_command"] = _append_scanner_option(config["scanner_command"], "--sp500-top-picks", int(args.sp500_top_picks or args.sp500_top_n or 5))
            config["scanner_command"] = _append_scanner_option(config["scanner_command"], "--emerging-top-n", int(args.emerging_top_n or 5))
        if args.disable_emerging_leaders:
            config["scanner_command"] = _append_scanner_flag(config["scanner_command"], "--disable-emerging-leaders")
        elif config["_emerging_leaders_enabled"]:
            config["scanner_command"] = _append_scanner_flag(config["scanner_command"], "--emerging-leaders")
            if args.emerging_universe:
                config["scanner_command"] = _append_scanner_option(config["scanner_command"], "--emerging-universe", args.emerging_universe)
        config["scanner_command"] = _append_scanner_option(config["scanner_command"], "--sp500-top-n", int(args.sp500_top_n or 5))
        if args.sp500_full:
            config["scanner_command"] = _append_scanner_flag(config["scanner_command"], "--sp500-full")
        if args.legacy_markdown_reports:
            config["scanner_command"] = _append_scanner_flag(config["scanner_command"], "--legacy-markdown-reports")
    if args.core_watchlist_full:
        config["scanner_command"] = _append_scanner_flag(config["scanner_command"], "--core-watchlist-full")
    if args.core_watchlist:
        config["_core_watchlist_enabled"] = True
        config["scanner_command"] = _append_scanner_flag(config["scanner_command"], "--core-watchlist")
    config["scanner_command"] = _decorate_scanner_command(config["scanner_command"], args, provider_mode)
    if config.get("provider_config_file"):
        config["scanner_command"] = _append_scanner_option(config["scanner_command"], "--provider-config", config["provider_config_file"])
    config["_ops_context"] = configure_ops_context(config, args)
    started_at = _utc_now()
    calendar = should_run_today(config, force=args.force)
    warnings: list[str] = []
    errors: list[str] = []
    if profile_resolution is not None:
        warnings.extend(profile_resolution.warnings)
        errors.extend(profile_resolution.errors)
    report_paths = _report_paths(config)
    email_result: dict[str, Any] = {"sent": False, "dry_run": bool(args.dry_run), "error_message": None}
    command_result: dict[str, Any] = {"success": False, "exit_code": None, "duration_seconds": None}
    digest_result = None
    digest_enabled = bool(config.get("email_digest", {}).get("enabled", False)) and not bool(args.disable_html_digest)
    digest_info = digest_log_fields(None, enabled=digest_enabled)
    status = "failed"
    run_id = started_at.replace("-", "").replace(":", "").replace("Z", "Z")
    heartbeat_path = resolve_path(config["automation_output_dir"]) / "heartbeat.json"
    scanner_heartbeat_path = resolve_path(config["nightly_output_dir"]) / "scanner_heartbeat.json"

    try:
        if args.health_check_only:
            result = run_health_check_only(config, args)
            print(f"{PRODUCT_BRAND} health status: {result['health'].get('overall_status')}")
            print(f"Health report: {result['paths'].get('latest_health_md')}")
            return 0

        if args.clear_stale_lock:
            result = run_clear_stale_lock(config, args)
            print(f"Lock status: {result.get('status')}")
            return 0 if result.get("status") in {"missing", "cleared"} else 1

        if args.rotate_logs:
            result = run_log_rotation(config, args)
            print(f"Log rotation status: {result.get('status')}")
            if result.get("rotated"):
                print(f"Rotated: {', '.join(result['rotated'])}")
            return 0 if not result.get("errors") else 1

        if _finnhub_paper_utility_requested(args):
            result = _run_finnhub_paper_utility(config, args)
            status = "success" if int(result.get("failed_count") or 0) == 0 else "failed"
            return _finish(config, started_at, calendar, command_result, report_paths, email_result, status, warnings, errors, digest_info, run_id=run_id, provider_mode="local-outputs-only")

        if _sandbox_paper_utility_requested(args):
            result = _run_sandbox_paper_utility(config, args)
            email_result = result.get("email_result", email_result) if isinstance(result.get("email_result"), dict) else email_result
            digest_info.update(_sandbox_paper_log_fields(result))
            status = "success" if int(result.get("failed_count") or 0) == 0 else "failed"
            return _finish(config, started_at, calendar, command_result, report_paths, email_result, status, warnings, errors, digest_info, run_id=run_id, provider_mode="local-outputs-only")

        _write_running_log(config, started_at, calendar, report_paths, provider_mode, run_id, "initializing")
        _write_automation_heartbeat(heartbeat_path, started_at, run_id, "initializing", provider_mode)

        if args.report_copy_check or args.strict_report_copy_check:
            _write_automation_heartbeat(heartbeat_path, started_at, run_id, "report_copy_check", "local-outputs-only", scanner_invoked=False)
            digest_dir = resolve_path(config["automation_output_dir"]) / "digests"
            copy_result = run_report_copy_quality(
                email_html=digest_dir / "latest_email_digest.html",
                interactive_html=digest_dir / "latest_interactive_report.html",
                output_dir=digest_dir,
                strict=bool(args.strict_report_copy_check),
            )
            warnings.extend(copy_result.get("warnings", []))
            errors.extend(copy_result.get("errors", []))
            status = "report_copy_check_failed" if copy_result.get("status") == "failed" else "report_copy_check"
            print(f"Report copy quality status: {copy_result.get('status')}")
            print(f"Report copy quality JSON: {copy_result.get('output_paths', {}).get('json')}")
            print(f"Report copy quality Markdown: {copy_result.get('output_paths', {}).get('markdown')}")
            digest_info.update(_local_output_log_fields("local-outputs-only", scanner_invoked=False))
            return _finish(config, started_at, calendar, command_result, report_paths, email_result, status, warnings, errors, digest_info, run_id=run_id, provider_mode="local-outputs-only")

        if getattr(args, "news_output_only", False):
            from projects.alphahunter.nightly.news_catalysts.news_integration import run_news_catalyst_gate_for_candidates

            digest_path = resolve_path(config["automation_output_dir"]) / "digests" / "latest_email_digest.json"
            candidates = _latest_digest_candidate_rows(digest_path)
            news_payload = run_news_catalyst_gate_for_candidates(
                candidates,
                config=_news_catalyst_config(args, provider_mode),
                provider_config=config,
                context="news_output_only",
            )
            output_paths = news_payload.get("output_paths", {}) if isinstance(news_payload.get("output_paths"), dict) else {}
            print(f"News gate report: {output_paths.get('news_gate_html')}")
            digest_info.update(
                {
                    "news_output_only": True,
                    "news_provider_calls_made": news_payload.get("news_provider_calls_made", 0),
                    "news_output_paths": output_paths,
                    "scanner_invoked": False,
                }
            )
            status = "news_output_only"
            return _finish(config, started_at, calendar, command_result, report_paths, email_result, status, warnings, errors, digest_info, run_id=run_id, provider_mode=provider_mode)

        if getattr(args, "sentiment_output_only", False):
            from projects.alphahunter.nightly.sentiment import run_sentiment_output_only

            _write_automation_heartbeat(heartbeat_path, started_at, run_id, "sentiment_output_only", provider_mode, scanner_invoked=False)
            sentiment_payload = run_sentiment_output_only(config, run_id=run_id)
            output_paths = sentiment_payload.get("output_paths", {}) if isinstance(sentiment_payload.get("output_paths"), dict) else {}
            print(f"Market sentiment: {output_paths.get('market_html')}")
            print(f"Sector sentiment: {output_paths.get('sector_html')}")
            print(f"Sentiment diagnostics: {output_paths.get('diagnostics_html')}")
            digest_info.update(
                {
                    "sentiment_output_only": True,
                    "sentiment_output_paths": output_paths,
                    "scanner_invoked": False,
                    "broker_call_occurred": False,
                    "preview_occurred": False,
                    "place_occurred": False,
                }
            )
            status = "sentiment_output_only"
            return _finish(config, started_at, calendar, command_result, report_paths, email_result, status, warnings, errors, digest_info, run_id=run_id, provider_mode=provider_mode)

        ticker_input = _ticker_analysis_input(args)
        if ticker_input or str(getattr(args, "smart_profile", "") or "") == "ticker-analysis":
            if not ticker_input:
                errors.append("ticker-analysis requires --ticker SYMBOL or --analyze-ticker SYMBOL")
                status = "ticker_analysis_failed"
                return _finish(config, started_at, calendar, command_result, report_paths, email_result, status, warnings, errors, digest_info, run_id=run_id, provider_mode=provider_mode)
            from projects.alphahunter.analysis.ticker import TickerAnalysisRequest, run_ticker_analysis

            _write_automation_heartbeat(heartbeat_path, started_at, run_id, "ticker_analysis", provider_mode, scanner_invoked=False)
            send_ticker_email = bool(getattr(args, "send_ticker_analysis_email", False) or getattr(args, "ticker_analysis_email", False))
            ticker_attachments_enabled = (
                send_ticker_email
                or getattr(args, "attach_reports", False)
                or getattr(args, "attach_interactive_report", False)
                or getattr(args, "attach_markdown_report", False)
                or getattr(args, "attach_json_summary", False)
                or getattr(args, "ticker_analysis_attach_tearsheet", False)
                or getattr(args, "ticker_analysis_attach_pdf", False)
                or getattr(args, "ticker_analysis_attach_html", False)
                or getattr(args, "ticker_analysis_attach_zip", False)
                or getattr(args, "ticker_analysis_attach_json", False)
                or getattr(args, "ticker_analysis_full_attachments", False)
            ) and not bool(getattr(args, "_no_report_attachments_explicit", False)) and not bool(getattr(args, "ticker_analysis_no_attachments", False))
            request = TickerAnalysisRequest(
                input_text=ticker_input,
                run_id=run_id,
                period=str(getattr(args, "ticker_analysis_period", None) or "1y"),
                interval=str(getattr(args, "ticker_analysis_interval", None) or "1d"),
                provider=str(getattr(args, "ticker_analysis_provider", None) or "auto"),
                provider_mode=provider_mode,
                include_charts=not bool(getattr(args, "ticker_analysis_no_charts", False)),
                chart_pack=bool(getattr(args, "ticker_analysis_chart_pack", False) or not getattr(args, "ticker_analysis_no_charts", False)),
                include_fundamentals=not bool(getattr(args, "ticker_analysis_no_fundamentals", False)),
                include_news=not bool(getattr(args, "ticker_analysis_no_news", False)),
                send_email=send_ticker_email,
                attachments_enabled=bool(ticker_attachments_enabled),
                attach_combined_tearsheet=not bool(getattr(args, "ticker_analysis_no_attachments", False)),
                attach_individual_chart_images=False,
                attach_pdf_report=not bool(getattr(args, "ticker_analysis_no_attachments", False)),
                attach_self_contained_html=not bool(getattr(args, "ticker_analysis_no_attachments", False)),
                attach_report_zip=bool(getattr(args, "ticker_analysis_attach_zip", False) or getattr(args, "ticker_analysis_full_attachments", False)),
                attach_json=bool(getattr(args, "ticker_analysis_attach_json", False) or getattr(args, "ticker_analysis_full_attachments", False)),
                attach_markdown=False,
                ticker_analysis_full_attachments=bool(getattr(args, "ticker_analysis_full_attachments", False)),
                ticker_analysis_no_attachments=bool(getattr(args, "ticker_analysis_no_attachments", False)),
                inline_tearsheet=not bool(getattr(args, "ticker_analysis_no_attachments", False)),
                output_only=bool(getattr(args, "ticker_analysis_output_only", False)),
                allow_stale_cache=bool(getattr(args, "ticker_analysis_allow_stale_cache", False)),
                seed_price=getattr(args, "ticker_analysis_seed_price", None),
                full_report=bool(getattr(args, "ticker_analysis_full", False)),
                compact=bool(getattr(args, "ticker_analysis_compact", False)),
            )
            result = run_ticker_analysis(request, automation_config=config, dry_run_email=bool(args.dry_run))
            warnings.extend(result.get("warnings", []))
            errors.extend(result.get("errors", []))
            email_result = result.get("email_result", email_result) if isinstance(result.get("email_result"), dict) else email_result
            output_paths = result.get("output_paths", {}) if isinstance(result.get("output_paths"), dict) else {}
            quality_status = str(output_paths.get("quality_status") or "")
            status = "ticker_analysis_failed" if errors or quality_status == "failed" else "ticker_analysis_email_sent" if email_result.get("sent") else "ticker_analysis"
            command_result = {"success": status != "ticker_analysis_failed", "exit_code": 0, "duration_seconds": None}
            digest_info.update(
                {
                    "ticker_analysis": True,
                    "ticker_analysis_symbol": result.get("ticker_resolution", {}).get("resolved_symbol"),
                    "ticker_analysis_output_paths": output_paths,
                    "scanner_invoked": False,
                    "broker_call_occurred": False,
                    "preview_occurred": False,
                    "place_occurred": False,
                }
            )
            _print_ticker_analysis_summary(result)
            return _finish(config, started_at, calendar, command_result, report_paths, email_result, status, warnings, errors, digest_info, run_id=run_id, provider_mode=provider_mode)

        if getattr(args, "earnings_provider_verify", False):
            from projects.alphahunter.data.earnings_provider_verification import run_earnings_provider_verification

            _write_automation_heartbeat(heartbeat_path, started_at, run_id, "earnings_provider_verify", provider_mode, scanner_invoked=False)
            verify = run_earnings_provider_verification(
                target_date=getattr(args, "earnings_provider_verify_date", None) or "tomorrow",
                source=getattr(args, "earnings_provider_verify_source", "all"),
                max_calls=int(getattr(args, "earnings_provider_verify_max_calls", 1) or 1),
                save_raw=bool(getattr(args, "earnings_provider_verify_save_raw", True)),
                provider_config=config,
            )
            warnings.extend(verify.get("warnings", []))
            errors.extend(verify.get("errors", []))
            command_result = {"success": not bool(verify.get("errors")), "exit_code": 0, "duration_seconds": None}
            status = "earnings_provider_verify_failed" if verify.get("errors") else "earnings_provider_verify"
            print(f"Earnings provider verification: {verify.get('output_paths', {}).get('html')}")
            digest_info.update(
                {
                    "earnings_provider_verify": True,
                    "earnings_provider_verify_sources": verify.get("sources_attempted", []),
                    "earnings_provider_verify_provider_calls_made": verify.get("provider_calls_made", 0),
                    "earnings_provider_verify_fmp_calls_made": verify.get("fmp_calls_made", 0),
                    "provider_calls_allowed": provider_mode not in {"cache-only", "local-outputs-only"},
                    "provider_calls_made": verify.get("provider_calls_made", 0),
                    "fmp_calls_made": verify.get("fmp_calls_made", 0),
                    "scanner_invoked": False,
                }
            )
            return _finish(config, started_at, calendar, command_result, report_paths, email_result, status, warnings, errors, digest_info, run_id=run_id, provider_mode=provider_mode)

        if getattr(args, "earnings_date", None):
            from projects.alphahunter.automation.earnings_calendar_mode import run_earnings_calendar_mode

            _write_automation_heartbeat(heartbeat_path, started_at, run_id, "earnings_calendar", provider_mode, scanner_invoked=False)
            result = run_earnings_calendar_mode(config, args, started_at=started_at, run_id=run_id, provider_mode=provider_mode)
            warnings.extend(result.get("warnings", []))
            errors.extend(result.get("errors", []))
            email_result = result.get("email_result", email_result) if isinstance(result.get("email_result"), dict) else email_result
            digest_info.update(result.get("digest_info", {}))
            sandbox_paper = result.get("sandbox_paper") if isinstance(result.get("sandbox_paper"), dict) else {}
            if sandbox_paper:
                digest_info.update(_sandbox_paper_log_fields(sandbox_paper))
            command_result = {"success": bool(result.get("status") not in {"earnings_calendar_failed", "email_failed"}), "exit_code": 0, "duration_seconds": None}
            status = str(result.get("status") or "earnings_calendar")
            output_paths = result.get("output_paths", {}) if isinstance(result.get("output_paths"), dict) else {}
            if output_paths.get("digest_html"):
                print(f"Earnings digest preview: {output_paths.get('digest_html')}")
            if output_paths.get("interactive_report"):
                print(f"Earnings interactive report: {output_paths.get('interactive_report')}")
            digest_info.update(_local_output_log_fields(provider_mode, scanner_invoked=False))
            return _finish(config, started_at, calendar, command_result, report_paths, email_result, status, warnings, errors, digest_info, run_id=run_id, provider_mode=provider_mode)

        if (args.preview_digest or args.preview_interactive_report) and provider_mode == "local-outputs-only":
            if sp500_top5_enabled:
                _ensure_sp500_top5_outputs(args, config, warnings)
            _write_automation_heartbeat(heartbeat_path, started_at, run_id, "building_digest", "local-outputs-only", scanner_invoked=False)
            digest_result = build_email_digest(
                config,
                digest_config_path=args.digest_config,
                preview=True,
                directional_signals_enabled=directional_signals_requested,
                include_directional_signals=args.include_directional_signals_in_email,
                core_watchlist_enabled=bool(args.core_watchlist),
                sp500_top5_enabled=sp500_top5_enabled,
                sp500_nightly_enabled=sp500_nightly_enabled,
                sp500_top_n=int(args.sp500_top_n or 5),
                sp500_top_movers=int(getattr(args, 'sp500_mover_count', None) or getattr(args, 'mover_count', None) or args.sp500_top_movers or 5),
                sp500_top_picks=int(args.sp500_top_picks or args.sp500_top_n or 5),
                emerging_leaders_enabled=_emerging_enabled(args, sp500_nightly_enabled),
                emerging_top_n=int(args.emerging_top_n or 5),
                sp500_ready_count=int(getattr(args, 'sp500_setup_count', None) or args.sp500_ready_count or args.sp500_top_picks or args.sp500_top_n or 5),
                emerging_ready_count=int(getattr(args, 'emerging_count', None) or args.emerging_ready_count or args.emerging_top_n or 5),
                require_ready_counts=_require_ready_counts(args, sp500_nightly_enabled),
                allow_partial_ready_email=bool(args.allow_partial_ready_email or getattr(args, 'allow_partial_email', False)),
                email_verbosity=_email_verbosity(args),
                include_not_ready_full_cards=bool(args.include_not_ready_full_cards),
                interactive_report=not args.preview_email_only,
            )
            digest_info = digest_log_fields(digest_result, enabled=digest_enabled)
            if digest_result is not None and _readiness_blocked(digest_result):
                digest_info.update(_attachment_log_fields({}))
            else:
                attachment_manifest = _maybe_package_attachments(args, config, sp500_top5_enabled, sp500_nightly_enabled, started_at)
                _apply_attachment_manifest_to_digest(digest_result, attachment_manifest)
                digest_info.update(_attachment_log_fields(attachment_manifest))
            sandbox_paper = _maybe_run_sandbox_paper_pipeline(config, args, digest_result, run_id)
            if sandbox_paper:
                digest_info.update(_sandbox_paper_log_fields(sandbox_paper))
                if sandbox_paper.get("email_result"):
                    email_result = sandbox_paper["email_result"]
            finnhub_paper = _maybe_run_finnhub_paper_pipeline(config, args, digest_result, run_id)
            if finnhub_paper:
                digest_info.update(_finnhub_paper_log_fields(finnhub_paper))
            production_preview = _maybe_run_production_preview_pipeline(config, args)
            if production_preview:
                digest_info.update(_production_preview_log_fields(production_preview))
                if production_preview.get("email_result"):
                    email_result = production_preview["email_result"]
            digest_info.update(_sp500_log_fields(args, sp500_top5_enabled))
            if digest_result is None:
                errors.append("email digest is disabled")
                status = "digest_failed"
            else:
                warnings.extend(digest_result.warnings)
                errors.extend(digest_result.errors)
                status = "digest_preview" if digest_result.success else "requested_count_not_filled" if _readiness_blocked(digest_result) else "digest_failed"
                if status == "requested_count_not_filled":
                    digest_info["email_blocked_reason"] = "requested_count_not_filled"
                if digest_result.preview_path:
                    print(f"Email digest preview: {digest_result.preview_path}")
                if digest_result.interactive_report_path:
                    print(f"Interactive report: {digest_result.interactive_report_path}")
            digest_info.update(_local_output_log_fields("local-outputs-only", scanner_invoked=False))
            return _finish(config, started_at, calendar, command_result, report_paths, email_result, status, warnings, errors, digest_info, run_id=run_id, provider_mode="local-outputs-only")

        if (args.send_digest_test and provider_mode == "local-outputs-only") or args.skip_scanner_use_latest or provider_mode == "local-outputs-only":
            if sp500_top5_enabled:
                _ensure_sp500_top5_outputs(args, config, warnings)
            _write_automation_heartbeat(heartbeat_path, started_at, run_id, "building_digest", "local-outputs-only", scanner_invoked=False)
            digest_result = build_email_digest(
                config,
                digest_config_path=args.digest_config,
                preview=True,
                test_subject=bool(args.send_digest_test),
                directional_signals_enabled=directional_signals_requested,
                include_directional_signals=args.include_directional_signals_in_email,
                core_watchlist_enabled=bool(args.core_watchlist),
                sp500_top5_enabled=sp500_top5_enabled,
                sp500_nightly_enabled=sp500_nightly_enabled,
                sp500_top_n=int(args.sp500_top_n or 5),
                sp500_top_movers=int(getattr(args, 'sp500_mover_count', None) or getattr(args, 'mover_count', None) or args.sp500_top_movers or 5),
                sp500_top_picks=int(args.sp500_top_picks or args.sp500_top_n or 5),
                emerging_leaders_enabled=_emerging_enabled(args, sp500_nightly_enabled),
                emerging_top_n=int(args.emerging_top_n or 5),
                sp500_ready_count=int(getattr(args, 'sp500_setup_count', None) or args.sp500_ready_count or args.sp500_top_picks or args.sp500_top_n or 5),
                emerging_ready_count=int(getattr(args, 'emerging_count', None) or args.emerging_ready_count or args.emerging_top_n or 5),
                require_ready_counts=_require_ready_counts(args, sp500_nightly_enabled),
                allow_partial_ready_email=bool(args.allow_partial_ready_email or getattr(args, 'allow_partial_email', False)),
                email_verbosity=_email_verbosity(args),
                include_not_ready_full_cards=bool(args.include_not_ready_full_cards),
                interactive_report=True,
            )
            digest_info = digest_log_fields(digest_result, enabled=digest_enabled)
            if digest_result is None:
                errors.append("email digest is disabled")
                status = "requested_count_not_filled" if _readiness_blocked(digest_result) else "digest_failed"
                if status == "requested_count_not_filled":
                    digest_info["email_blocked_reason"] = "requested_count_not_filled"
                digest_info.update(_local_output_log_fields("local-outputs-only", scanner_invoked=False))
                return _finish(config, started_at, calendar, command_result, report_paths, email_result, status, warnings, errors, digest_info, run_id=run_id, provider_mode="local-outputs-only")
            sandbox_paper = _maybe_run_sandbox_paper_pipeline(config, args, digest_result, run_id)
            if sandbox_paper:
                digest_info.update(_sandbox_paper_log_fields(sandbox_paper))
                if sandbox_paper.get("email_result"):
                    email_result = sandbox_paper["email_result"]
                if _sandbox_paper_email_only(args):
                    if not email_result.get("success", True):
                        errors.append(email_result.get("error_message") or "sandbox paper order email failed")
                    digest_info.update(_local_output_log_fields("local-outputs-only", scanner_invoked=False))
                    return _finish(config, started_at, calendar, command_result, report_paths, email_result, "success" if email_result.get("success", True) else "email_failed", warnings, errors, digest_info, run_id=run_id, provider_mode="local-outputs-only")
            finnhub_paper = _maybe_run_finnhub_paper_pipeline(config, args, digest_result, run_id)
            if finnhub_paper:
                digest_info.update(_finnhub_paper_log_fields(finnhub_paper))
            production_preview = _maybe_run_production_preview_pipeline(config, args)
            if production_preview:
                digest_info.update(_production_preview_log_fields(production_preview))
                if production_preview.get("email_result"):
                    email_result = production_preview["email_result"]
                if getattr(args, "production_preview_only", False):
                    status = "production_preview" if production_preview.get("status") not in {"failed"} else "production_preview_failed"
                    digest_info.update(_local_output_log_fields("local-outputs-only", scanner_invoked=False))
                    return _finish(config, started_at, calendar, command_result, report_paths, email_result, status, warnings, errors, digest_info, run_id=run_id, provider_mode="local-outputs-only")
            warnings.extend(digest_result.warnings)
            if not digest_result.success:
                errors.extend(digest_result.errors)
                if _readiness_blocked(digest_result):
                    status = "requested_count_not_filled"
                    digest_info["email_blocked_reason"] = "requested_count_not_filled"
                    if _send_requested_count_failure_alert_enabled(args) and _fill_terminal_failure(digest_result):
                        email_result = _send_readiness_failure_alert(config, args, started_at, digest_result)
                        status = "readiness_failure_alert_sent" if email_result.get("success") else "digest_failed"
                else:
                    status = "digest_failed"
                digest_info.update(_local_output_log_fields("local-outputs-only", scanner_invoked=False))
                return _finish(config, started_at, calendar, command_result, report_paths, email_result, status, warnings, errors, digest_info, run_id=run_id, provider_mode="local-outputs-only")
            attachment_manifest = _maybe_package_attachments(args, config, sp500_top5_enabled, sp500_nightly_enabled, started_at)
            _apply_attachment_manifest_to_digest(digest_result, attachment_manifest)
            html_body = None if args.plain_text_email or args.disable_html_digest else digest_result.html
            attachments = attachment_paths_from_manifest(attachment_manifest)
            inline_images = inline_image_paths_from_manifest(attachment_manifest)
            email_result = Emailer(config).send_email(
                digest_result.subject,
                digest_result.text,
                attachments,
                dry_run=args.dry_run,
                html_body=html_body,
                plain_text=digest_result.text,
                inline_images=inline_images,
            )
            digest_info = digest_log_fields(
                digest_result,
                enabled=digest_enabled,
                html_sent=bool(html_body and email_result.get("success")),
                plain_text_fallback=bool(digest_result.text),
            )
            digest_info.update(_attachment_log_fields(attachment_manifest))
            digest_info.update(_sp500_log_fields(args, sp500_top5_enabled))
            status = "test_email_sent" if args.send_digest_test and email_result["success"] else "success" if email_result["success"] else "email_failed"
            if not email_result["success"]:
                errors.append(email_result.get("error_message") or "test digest email failed")
            digest_info.update(_local_output_log_fields("local-outputs-only", scanner_invoked=False))
            return _finish(config, started_at, calendar, command_result, report_paths, email_result, status, warnings, errors, digest_info, run_id=run_id, provider_mode="local-outputs-only")

        if args.test_email:
            subject, body = render_test_email(config)
            email_result = Emailer(config).send_email(subject, body, dry_run=args.dry_run)
            status = "test_email_sent" if email_result["success"] else "email_failed"
            if not email_result["success"]:
                errors.append(email_result.get("error_message") or "test email failed")
            return _finish(config, started_at, calendar, command_result, report_paths, email_result, status, warnings, errors, digest_info, run_id=run_id, provider_mode=provider_mode)

        if args.dry_run:
            print(f"Dry run: would evaluate trading day {calendar['date']} and run command: {config['scanner_command']}")
            status = "dry_run"
            return _finish(config, started_at, calendar, command_result, report_paths, email_result, status, warnings, errors, digest_info, run_id=run_id, provider_mode=provider_mode)

        if not calendar["is_trading_day"]:
            print(f"Skipped: {calendar['skip_reason']}")
            status = "skipped"
            return _finish(config, started_at, calendar, command_result, report_paths, email_result, status, warnings, errors, digest_info, run_id=run_id, provider_mode=provider_mode)

        lock = maybe_acquire_lock(config, args, config["scanner_command"])
        if lock.get("status") == "already_running":
            warnings.extend(lock.get("warnings", []))
            status = "already_running"
            return _finish(config, started_at, calendar, command_result, report_paths, email_result, status, warnings, errors, digest_info, run_id=run_id, provider_mode=provider_mode)

        _write_automation_heartbeat(heartbeat_path, started_at, run_id, "running_scanner", provider_mode, scanner_invoked=True)
        command_result = run_command(
            config["scanner_command"],
            timeout_seconds=int(config["scanner_timeout_seconds"]),
            cwd=str(resolve_path(".")),
            max_runtime_seconds=_max_runtime_seconds(args, config),
            heartbeat_path=heartbeat_path,
            child_heartbeat_path=scanner_heartbeat_path,
            heartbeat_stale_seconds=_child_watchdog(config).get("heartbeat_stale_seconds"),
            kill_after_stale_seconds=_child_watchdog(config).get("kill_after_stale_seconds"),
            progress=bool(args.progress or (config.get("progress", {}) if isinstance(config.get("progress", {}), dict) else {}).get("enabled", False)),
            progress_interval_seconds=int((config.get("progress", {}) if isinstance(config.get("progress", {}), dict) else {}).get("interval_seconds", 15)),
            heartbeat_extra={"run_id": run_id, "provider_mode": provider_mode, "lock_file": lock.get("lock_file")},
        )
        _maybe_retry_scanner_command(config, command_result, warnings)
        if not command_result["success"]:
            errors.append(command_result.get("error_message") or "scanner command failed")
            status = "scanner_failed"
            stale_sent = False
            if _stale_fallback_enabled(args, config):
                stale_result = _maybe_send_stale_digest(config, args, started_at, errors[-1], digest_enabled, directional_signals_requested)
                if stale_result.get("attempted"):
                    email_result = stale_result.get("email_result", email_result)
                    digest_info = stale_result.get("digest_info", digest_info)
                    stale_sent = bool(email_result.get("success"))
                    warnings.append("fresh scanner run failed; latest digest fallback attempted")
            if not stale_sent:
                email_result = _maybe_send_failure(config, args, started_at, "scanner_command", errors[-1], report_paths)
            if email_result.get("error_message"):
                errors.append(email_result["error_message"])
                status = "email_failed" if config["email"].get("send_on_failure", True) else status
            elif stale_sent:
                status = "stale_report_sent"
            return _finish(config, started_at, calendar, command_result, report_paths, email_result, status, warnings, errors, digest_info, run_id=run_id, provider_mode=provider_mode)

        missing_outputs = [str(path) for path in report_paths.values() if not path.exists()]
        if missing_outputs:
            errors.append(f"scanner succeeded but expected outputs are missing: {missing_outputs}")
            status = "scanner_failed"
            email_result = _maybe_send_failure(config, args, started_at, "output_verification", errors[-1], report_paths)
            return _finish(config, started_at, calendar, command_result, report_paths, email_result, status, warnings, errors, digest_info, run_id=run_id, provider_mode=provider_mode)

        report_json = json.loads(report_paths["latest_report_json"].read_text(encoding="utf-8"))
        report_markdown = report_paths["latest_report_markdown"].read_text(encoding="utf-8")
        if args.print_report:
            print(report_markdown)
        if digest_enabled:
            if sp500_top5_enabled:
                _ensure_sp500_top5_outputs(args, config, warnings)
            digest_result = build_email_digest(
                config,
                digest_config_path=args.digest_config,
                preview=True,
                directional_signals_enabled=directional_signals_requested,
                include_directional_signals=args.include_directional_signals_in_email,
                core_watchlist_enabled=bool(args.core_watchlist),
                sp500_top5_enabled=sp500_top5_enabled,
                sp500_nightly_enabled=sp500_nightly_enabled,
                sp500_top_n=int(args.sp500_top_n or 5),
                sp500_top_movers=int(getattr(args, 'sp500_mover_count', None) or getattr(args, 'mover_count', None) or args.sp500_top_movers or 5),
                sp500_top_picks=int(args.sp500_top_picks or args.sp500_top_n or 5),
                emerging_leaders_enabled=_emerging_enabled(args, sp500_nightly_enabled),
                emerging_top_n=int(args.emerging_top_n or 5),
                sp500_ready_count=int(getattr(args, 'sp500_setup_count', None) or args.sp500_ready_count or args.sp500_top_picks or args.sp500_top_n or 5),
                emerging_ready_count=int(getattr(args, 'emerging_count', None) or args.emerging_ready_count or args.emerging_top_n or 5),
                require_ready_counts=_require_ready_counts(args, sp500_nightly_enabled),
                allow_partial_ready_email=bool(args.allow_partial_ready_email or getattr(args, 'allow_partial_email', False)),
                email_verbosity=_email_verbosity(args),
                include_not_ready_full_cards=bool(args.include_not_ready_full_cards),
                interactive_report=True,
            )
            if digest_result:
                warnings.extend(digest_result.warnings)
                if not digest_result.success:
                    if _readiness_blocked(digest_result):
                        warnings.append("normal email blocked; requested section counts were not filled")
                    else:
                        warnings.append("digest build failed; falling back to legacy plain-text email")
                    errors.extend(digest_result.errors)
            digest_info = digest_log_fields(digest_result, enabled=digest_enabled)
            if digest_result and _readiness_blocked(digest_result):
                digest_info["email_blocked_reason"] = "requested_count_not_filled"
            if args.preview_digest or args.preview_interactive_report:
                digest_info.update(_sp500_log_fields(args, sp500_top5_enabled))
                if digest_result is None:
                    errors.append("email digest is disabled")
                    status = "digest_failed"
                else:
                    status = "digest_preview" if digest_result.success else "requested_count_not_filled" if _readiness_blocked(digest_result) else "digest_failed"
                    if digest_result.preview_path:
                        print(f"Email digest preview: {digest_result.preview_path}")
                    if digest_result.interactive_report_path:
                        print(f"Interactive report: {digest_result.interactive_report_path}")
                return _finish(config, started_at, calendar, command_result, report_paths, email_result, status, warnings, errors, digest_info, run_id=run_id, provider_mode=provider_mode)
            sandbox_paper = _maybe_run_sandbox_paper_pipeline(config, args, digest_result, run_id)
            if sandbox_paper:
                digest_info.update(_sandbox_paper_log_fields(sandbox_paper))
                if sandbox_paper.get("email_result"):
                    email_result = sandbox_paper["email_result"]
                if _sandbox_paper_email_only(args):
                    if not email_result.get("success", True):
                        errors.append(email_result.get("error_message") or "sandbox paper order email failed")
                    status = "success" if email_result.get("success", True) else "email_failed"
                    return _finish(config, started_at, calendar, command_result, report_paths, email_result, status, warnings, errors, digest_info, run_id=run_id, provider_mode=provider_mode)
            finnhub_paper = _maybe_run_finnhub_paper_pipeline(config, args, digest_result, run_id)
            if finnhub_paper:
                digest_info.update(_finnhub_paper_log_fields(finnhub_paper))
            production_preview = _maybe_run_production_preview_pipeline(config, args)
            if production_preview:
                digest_info.update(_production_preview_log_fields(production_preview))
                if production_preview.get("email_result"):
                    email_result = production_preview["email_result"]
                if getattr(args, "production_preview_only", False):
                    status = "production_preview" if production_preview.get("status") not in {"failed"} else "production_preview_failed"
                    return _finish(config, started_at, calendar, command_result, report_paths, email_result, status, warnings, errors, digest_info, run_id=run_id, provider_mode=provider_mode)
        if args.skip_email or not config["email"].get("enabled", True):
            email_result = {"success": True, "dry_run": True, "sent": False, "error_message": None}
            status = "success"
        else:
            attachments = []
            if config["report"].get("attach_markdown", True):
                attachments.append(report_paths["latest_report_markdown"])
            if config["report"].get("attach_json", True):
                attachments.append(report_paths["latest_report_json"])
            if digest_result and digest_result.success:
                subject = digest_result.subject
                body = digest_result.text
                html_body = None if args.plain_text_email else digest_result.html
                attachment_manifest = _maybe_package_attachments(args, config, sp500_top5_enabled, sp500_nightly_enabled, started_at)
                _apply_attachment_manifest_to_digest(digest_result, attachment_manifest)
                html_body = None if args.plain_text_email else digest_result.html
                attachments = attachment_paths_from_manifest(attachment_manifest)
                inline_images = inline_image_paths_from_manifest(attachment_manifest)
                email_result = Emailer(config).send_success_report(subject, body, attachments, html_body=html_body, plain_text=digest_result.text, inline_images=inline_images)
                digest_info = digest_log_fields(
                    digest_result,
                    enabled=digest_enabled,
                    html_sent=bool(html_body and email_result.get("success")),
                    plain_text_fallback=bool(digest_result.text),
                )
                digest_info.update(_attachment_log_fields(attachment_manifest))
                digest_info.update(_sp500_log_fields(args, sp500_top5_enabled))
            elif digest_result and _readiness_blocked(digest_result):
                warnings.append("normal email blocked; requested section counts were not filled")
                digest_info["email_blocked_reason"] = "requested_count_not_filled"
                if _send_requested_count_failure_alert_enabled(args) and _fill_terminal_failure(digest_result):
                    email_result = _send_readiness_failure_alert(config, args, started_at, digest_result)
                    status = "readiness_failure_alert_sent" if email_result.get("success") else "digest_failed"
                    if not email_result.get("success"):
                        errors.append(email_result.get("error_message") or "readiness failure alert failed")
                else:
                    email_result = {"success": True, "dry_run": True, "sent": False, "error_message": None}
                    status = "requested_count_not_filled"
            else:
                subject = success_subject(config, calendar["date"])
                body = render_success_email(report_json, report_markdown, config, {key: str(path) for key, path in report_paths.items()})
                email_result = Emailer(config).send_success_report(subject, body, attachments)
            warnings.extend(email_result.get("warnings", []))
            if status not in {"requested_count_not_filled", "actionable_count_not_met", "ready_count_not_met", "readiness_failure_alert_sent", "digest_failed"}:
                status = "success" if email_result["success"] else "email_failed"
                if not email_result["success"]:
                    errors.append(email_result.get("error_message") or "email failed")
        return _finish(config, started_at, calendar, command_result, report_paths, email_result, status, warnings, errors, digest_info, run_id=run_id, provider_mode=provider_mode)
    except Exception as exc:
        errors.append(f"{type(exc).__name__}: {exc}")
        return _finish(config, started_at, calendar, command_result, report_paths, email_result, "failed", warnings, errors, digest_info, run_id=run_id, provider_mode=provider_mode)


def _maybe_send_failure(config: dict[str, Any], args: argparse.Namespace, started_at: str, stage: str, error_summary: str, report_paths: dict[str, Path]) -> dict[str, Any]:
    if args.skip_email or getattr(args, "no_failure_email", False) or not config["email"].get("enabled", True) or not config["email"].get("send_on_failure", True):
        return {"success": True, "dry_run": True, "sent": False, "error_message": None}
    subject = failure_subject(config, started_at[:10])
    log_path = str(resolve_path(config["automation_output_dir"]) / "latest_automation_log.json")
    body = render_failure_email(started_at, stage, error_summary, log_path, report_paths["latest_report_markdown"].exists())
    contract = _runner_failure_contract(
        subject=subject,
        stage=stage,
        error_summary=error_summary,
        generated_at=started_at,
        body=body,
        remediation_command="python3 -m projects.alphahunter.automation.run_premarket --profile-doctor",
    )
    return Emailer(config).send_email(contract.subject, contract.plain_text_body, dry_run=args.dry_run, html_body=contract.html_body, plain_text=contract.plain_text_body, inline_images=contract.inline_images)


def _apply_market_data_provider_runtime(args: argparse.Namespace, config: dict[str, Any], provider_mode: str) -> None:
    enabled = _etrade_market_data_enabled(args, provider_mode)
    provider_config = load_provider_config()
    etrade_cfg = provider_config.setdefault("etrade_market_data", {})
    etrade_cfg.update(
        {
            "enabled": enabled,
            "use_as_primary_quote_provider": enabled and getattr(args, "market_data_primary", "auto") in {"auto", "etrade"},
            "environment": getattr(args, "etrade_quote_env", "production") or "production",
            "default_detail_flag": getattr(args, "etrade_quote_detail", "ALL") or "ALL",
            "require_earnings_date": bool(getattr(args, "etrade_require_earnings_date", False) or enabled),
            "batch_size": int(getattr(args, "etrade_quote_batch_size", 25) or 25),
            "max_quote_calls_per_run": int(getattr(args, "max_etrade_quote_calls", 40) or 40),
            "require_realtime_for_sandbox_eligibility": True if getattr(args, "allow_delayed_quotes_for_orders", False) is False else bool(getattr(args, "require_realtime_quotes", True)),
            "allow_delayed_for_analysis": bool(getattr(args, "allow_delayed_quotes_for_analysis", True)),
            "never_use_sandbox_quotes_for_live_selection": True,
        }
    )
    provider_config["market_data_primary"] = getattr(args, "market_data_primary", "auto") or "auto"
    provider_config.setdefault("enabled_providers", {}).setdefault("etrade", {"requires_api_key": True, "role": "primary_quote_market_snapshot"})
    provider_config["enabled_providers"]["etrade"]["enabled"] = bool(enabled)
    if enabled and getattr(args, "market_data_primary", "auto") in {"auto", "etrade"}:
        provider_config["primary_provider"] = "etrade"
        provider_config["fallback_providers"] = ["yfinance", "fmp", "finnhub"]
        provider_config.setdefault("field_preference", {}).setdefault("latest_price", [])
        provider_config["field_preference"]["latest_price"] = _prefer_first(provider_config["field_preference"]["latest_price"], "etrade")
        provider_config.setdefault("field_preference", {}).setdefault("earnings_date", [])
        provider_config["field_preference"]["earnings_date"] = _prefer_first(provider_config["field_preference"]["earnings_date"], "etrade")
    elif getattr(args, "market_data_primary", "auto") in {"yfinance", "fmp"}:
        primary = getattr(args, "market_data_primary")
        provider_config["primary_provider"] = primary
        provider_config["fallback_providers"] = [name for name in ["yfinance", "fmp", "finnhub"] if name != primary]
    elif not enabled and bool(getattr(args, "finnhub_paper_ready_now", False) or getattr(args, "finnhub_paper_refresh", False) or getattr(args, "finnhub_paper_performance", False)):
        # Universe research should not spend the Finnhub free-tier budget.
        # Finnhub is reserved for company news and final paper-trading quotes.
        provider_config["primary_provider"] = "yfinance"
        provider_config["fallback_providers"] = ["fmp"]
        provider_config.setdefault("enabled_providers", {}).setdefault("finnhub", {"enabled": True})
        provider_config["enabled_providers"]["finnhub"]["enabled"] = False
        provider_config.setdefault("field_preference", {}).setdefault("latest_price", [])
        provider_config["field_preference"]["latest_price"] = _prefer_first(
            [name for name in provider_config["field_preference"]["latest_price"] if name != "finnhub"],
            "yfinance",
        )
    if getattr(args, "max_fmp_calls", None) is not None:
        provider_config.setdefault("fmp_budget", {})["max_live_calls_per_run"] = int(args.max_fmp_calls)
    out = resolve_path("projects/alphahunter/output/nightly/provider_logs")
    out.mkdir(parents=True, exist_ok=True)
    runtime_path = out / "runtime_provider_config.json"
    runtime_path.write_text(json.dumps(provider_config, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    config["provider_config_file"] = str(runtime_path)
    config["_runtime_provider_config_file"] = str(runtime_path)
    config["etrade_market_data"] = dict(etrade_cfg)
    config["market_data_primary"] = provider_config.get("market_data_primary")
    config["require_realtime_quotes"] = True if not getattr(args, "allow_delayed_quotes_for_orders", False) else bool(getattr(args, "require_realtime_quotes", False))
    config["block_sandbox_if_delayed_quote"] = True if not getattr(args, "allow_delayed_quotes_for_orders", False) else bool(getattr(args, "block_sandbox_if_delayed_quote", False))
    config["max_etrade_quote_calls"] = int(getattr(args, "max_etrade_quote_calls", 40) or 40)
    write_quote_provider_routing(provider_config)
    write_provider_usage(
        {
            "provider": "etrade",
            "environment": etrade_cfg.get("environment"),
            "etrade_quote_calls_attempted": 0,
            "etrade_quote_calls_succeeded": 0,
            "etrade_quote_calls_failed": 0,
            "symbols_requested": [],
            "symbols_returned": [],
            "symbols_missing": [],
            "fallback_provider_used": None,
            "fmp_calls_avoided_estimate": 0,
            "realtime_count": 0,
            "delayed_count": 0,
            "unknown_count": 0,
            "sandbox_sample_count": 0,
            "token_renew_attempted": False,
            "token_renew_result": None,
            "warnings": ["No E*TRADE quote call has been made in this process yet."],
            "errors": [],
        }
    )


def _etrade_market_data_enabled(args: argparse.Namespace, provider_mode: str) -> bool:
    if bool(getattr(args, "disable_etrade_market_data", False)):
        return False
    if bool(getattr(args, "etrade_market_data", False)):
        return True
    if getattr(args, "market_data_primary", "auto") == "etrade":
        return True
    return bool(provider_mode == "live" and getattr(args, "market_data_primary", "auto") == "auto")


def _prefer_first(values: list[Any], provider: str) -> list[str]:
    output = [provider]
    for value in values:
        text = str(value)
        if text and text != provider and text not in output:
            output.append(text)
    return output


def _apply_nightly_sp500_defaults(args: argparse.Namespace, config: dict[str, Any]) -> bool:
    if not bool(getattr(args, "nightly_sp500", False)):
        return False
    if bool(getattr(args, "_attach_reports_explicit", False)) and not bool(getattr(args, "_no_report_attachments_explicit", False)):
        args.attach_reports = True
        args.no_report_attachments = False
    args.force = True
    args.sp500 = True
    args.sp500_top5 = True
    args.sp500_top_movers = int(getattr(args, "sp500_mover_count", None) or getattr(args, "mover_count", None) or args.sp500_top_movers or 5)
    args.sp500_top_picks = int(getattr(args, "sp500_setup_count", None) or args.sp500_top_picks or args.sp500_top_n or 5)
    args.sp500_top_n = int(args.sp500_top_picks)
    args.provider_mode = args.provider_mode or "cache-first"
    args.max_runtime_minutes = args.max_runtime_minutes or 10
    args.max_fmp_calls = args.max_fmp_calls if args.max_fmp_calls is not None else 25
    args.progress = True
    args.use_latest_on_scanner_failure = True
    args.send_stale_report_on_failure = True
    args.directional_signals = True
    args.include_directional_signals_in_email = True
    args.technical_indicators = True
    args.research_plans = True
    args.emerging_leaders = not bool(getattr(args, "disable_emerging_leaders", False))
    args.emerging_top_n = int(getattr(args, "emerging_count", None) or getattr(args, "emerging_top_n", None) or 5)
    args.sp500_ready_count = int(getattr(args, "sp500_setup_count", None) or getattr(args, "sp500_ready_count", None) or args.sp500_top_picks or args.sp500_top_n or 5)
    args.emerging_ready_count = int(getattr(args, "emerging_count", None) or getattr(args, "emerging_ready_count", None) or args.emerging_top_n or 5)
    args.require_ready_counts = True
    args.fill_requested_counts = not bool(getattr(args, "disable_fill_requested_counts", False))
    if bool(getattr(args, "allow_partial_email", False)):
        args.allow_partial_ready_email = True
    args.emerging_universe = getattr(args, "emerging_universe", None) or "market"
    if not args.no_report_attachments:
        args.attach_reports = True
    args.html_reports_only = True
    config["_run_profile"] = "sp500-nightly"
    config["_smart_defaults_applied"] = True
    config["_sp500_nightly_enabled"] = True
    config["_sp500_top_movers"] = int(args.sp500_top_movers)
    config["_sp500_mover_count"] = int(args.sp500_top_movers)
    config["_sp500_top_picks"] = int(args.sp500_top_picks)
    config["_sp500_setup_count"] = int(args.sp500_ready_count)
    config["_sp500_ready_count"] = int(args.sp500_ready_count)
    config["_emerging_leaders_enabled"] = not bool(getattr(args, "disable_emerging_leaders", False))
    config["_emerging_top_n"] = int(args.emerging_top_n)
    config["_emerging_ready_count"] = int(args.emerging_ready_count)
    config["_emerging_count"] = int(args.emerging_ready_count)
    config["_emerging_universe"] = args.emerging_universe
    config["_continue_until_filled"] = bool(getattr(args, "continue_until_filled", False))
    config["_disable_fill_requested_counts"] = bool(getattr(args, "disable_fill_requested_counts", False))
    config["_fill_hard_timeout_minutes"] = int(getattr(args, "fill_hard_timeout_minutes", None) or 60)
    config["_fill_max_total_candidates"] = int(getattr(args, "fill_max_total_candidates", None) or 1500)
    config["_fill_max_provider_calls"] = int(getattr(args, "fill_max_provider_calls", None) or 200)
    config["_fill_mode"] = str(getattr(args, "fill_mode", "research") or "research")
    config["_require_news_for_analysis"] = bool(getattr(args, "require_news_for_analysis", False))
    config["_require_news_for_sandbox"] = bool(
        getattr(args, "require_news_for_sandbox", False)
        and (getattr(args, "sandbox_paper_ready_now", False) or getattr(args, "finnhub_paper_ready_now", False))
    )
    config["_news_catalyst_check_enabled"] = not bool(getattr(args, "disable_news_catalyst_check", False))
    config["_news_provider"] = getattr(args, "news_provider", "auto")
    config["_news_lookback_hours"] = int(getattr(args, "news_lookback_hours", 72) or 72)
    config["_max_runtime_minutes"] = args.max_runtime_minutes
    config["_progress"] = bool(getattr(args, "progress", False))
    config["_live_gainers_enabled"] = not bool(getattr(args, "disable_live_gainers", False))
    config["_seed_gainer_tickers"] = getattr(args, "seed_gainer_tickers", None) or ""
    config["_max_live_gainer_provider_calls"] = int(getattr(args, "max_live_gainer_provider_calls", None) or args.max_fmp_calls or 25)
    if getattr(args, "smart_nightly_config", None):
        config["smart_nightly_config_file"] = args.smart_nightly_config
    return True


def _emerging_enabled(args: argparse.Namespace, sp500_nightly_enabled: bool) -> bool:
    if bool(getattr(args, "disable_emerging_leaders", False)):
        return False
    return bool(sp500_nightly_enabled or getattr(args, "emerging_leaders", False))


def _require_ready_counts(args: argparse.Namespace, sp500_nightly_enabled: bool) -> bool:
    if bool(getattr(args, "disable_fill_requested_counts", False)):
        return False
    if bool(getattr(args, "allow_partial_email", False)) or bool(getattr(args, "allow_partial_ready_email", False)):
        return False
    return bool(getattr(args, "fill_requested_counts", False) or getattr(args, "require_ready_counts", False) or sp500_nightly_enabled)


def _readiness_blocked(digest_result: Any) -> bool:
    if not digest_result:
        return False
    return str(getattr(digest_result, "safety_status", "")) in {
        "requested_count_not_filled",
        "blocked_ready_count_not_met",
        "blocked_actionable_count_not_met",
    }


def _ticker_analysis_input(args: argparse.Namespace) -> str:
    return str(
        getattr(args, "ticker", None)
        or getattr(args, "analyze_ticker", None)
        or getattr(args, "ticker_analysis_symbol", None)
        or ""
    ).strip()


def _print_ticker_analysis_summary(result: dict[str, Any]) -> None:
    from projects.alphahunter.analysis.semantics.precision_policy import display_price

    resolution = result.get("ticker_resolution", {}) if isinstance(result.get("ticker_resolution"), dict) else {}
    quote = result.get("quote", {}) if isinstance(result.get("quote"), dict) else {}
    setup = result.get("setup_plan", {}) if isinstance(result.get("setup_plan"), dict) else {}
    verdict = result.get("verdict", {}) if isinstance(result.get("verdict"), dict) else {}
    semantics = result.get("decision_semantics", {}) if isinstance(result.get("decision_semantics"), dict) else {}
    precision = semantics.get("precision_policy", {}) if isinstance(semantics.get("precision_policy"), dict) else {}
    rr = semantics.get("reward_risk_framework", {}) if isinstance(semantics.get("reward_risk_framework"), dict) else {}
    stops = semantics.get("stop_framework", {}) if isinstance(semantics.get("stop_framework"), dict) else {}
    market = result.get("market_sentiment", {}) if isinstance(result.get("market_sentiment"), dict) else {}
    sector = result.get("sector_sentiment", {}) if isinstance(result.get("sector_sentiment"), dict) else {}
    news = result.get("news_catalyst", {}) if isinstance(result.get("news_catalyst"), dict) else {}
    paths = result.get("output_paths", {}) if isinstance(result.get("output_paths"), dict) else {}
    symbol = resolution.get("resolved_symbol") or result.get("input") or "UNKNOWN"
    print(f"{PRODUCT_BRAND} Ticker Analysis: {symbol}")
    print(f"Trend View: {semantics.get('trend_view') or verdict.get('overall_label') or 'Unavailable'}")
    print(f"Trade Action: {semantics.get('trade_action') or verdict.get('setup_action') or setup.get('readiness_status') or 'Unavailable'}")
    print(f"Execution Readiness: {semantics.get('execution_readiness') or verdict.get('execution_readiness') or 'Unavailable'}")
    print(f"Current: {display_price(quote.get('current_price'), precision, 'current_price')}")
    if setup.get("ideal_entry_low") is not None:
        print(f"Entry: {display_price(setup.get('ideal_entry_low'), precision, 'ideal_entry_low')} - {display_price(setup.get('ideal_entry_high'), precision, 'ideal_entry_high')} or breakout above {display_price(setup.get('breakout_trigger'), precision)}")
        print(f"Targets: {display_price(setup.get('target_1'), precision, 'target_1')} / {display_price(setup.get('target_2'), precision, 'target_2')}")
        print(f"Tactical Stop: {display_price((stops.get('tactical_stop') or {}).get('level'), precision, 'tactical_invalidation')}")
        print(f"Structural Invalidation: {display_price((stops.get('structural_invalidation') or {}).get('level') or setup.get('invalidation_level'), precision, 'structural_invalidation')}")
        print(f"R/R Basis: {rr.get('displayed_rr_basis') or 'Unavailable'}")
        print(f"Swing R/R: {rr.get('rr_to_target_1_tactical') or rr.get('rr_to_target_1_swing') or 'Unavailable'}")
        print(f"Structural R/R to T1: {rr.get('rr_to_target_1_structural') or 'Unavailable'}")
    else:
        print("Entry: setup levels unavailable")
    print(f"Market: {market.get('market_regime_label') or 'Unknown'}")
    print(f"Sector: {sector.get('sector_regime_label') or 'Unknown'}")
    print(f"News / Event Reaction: {semantics.get('news_reaction_state') or news.get('news_impact_on_view') or news.get('news_gate_status') or 'Unavailable'}")
    if paths.get("html"):
        print(f"Report: {paths.get('html')}")


def _fill_terminal_failure(digest_result: Any) -> bool:
    if not digest_result or not getattr(digest_result, "json_path", None):
        return False
    try:
        payload = _read_json_file(Path(digest_result.json_path))
    except Exception:
        return False
    fill = payload.get("requested_count_fill") if isinstance(payload.get("requested_count_fill"), dict) else {}
    status = str(fill.get("status") or "")
    return status in {
        "exhausted_all_pools",
        "provider_budget_exhausted",
        "user_hard_timeout_reached",
        "failed_internal_error",
    }


def _send_requested_count_failure_alert_enabled(args: argparse.Namespace) -> bool:
    return bool(getattr(args, "send_fill_failure_alert", False) or getattr(args, "send_readiness_failure_alert", False))


def _send_readiness_failure_alert(config: dict[str, Any], args: argparse.Namespace, started_at: str, digest_result: Any) -> dict[str, Any]:
    if args.skip_email or not config["email"].get("enabled", True):
        return {"success": True, "dry_run": True, "sent": False, "error_message": None}
    subject = f"{PRODUCT_BRAND} Fill Alert - Requested Count Not Met - {started_at[:10]}"
    body = (
        f"{PRODUCT_BRAND} did not send the normal nightly brief because requested section counts were not met. "
        "Local diagnostics were written."
    )
    if getattr(args, "include_readiness_diagnostics_in_alert", False) or getattr(args, "include_fill_diagnostics_in_alert", False):
        body += "\n\n" + "\n".join(str(item) for item in getattr(digest_result, "errors", [])[:8])
    contract = _runner_failure_contract(
        subject=subject,
        stage="requested_count_not_filled",
        error_summary=body,
        generated_at=started_at,
        body=body,
        remediation_command="python3 -m projects.alphahunter.automation.run_premarket --smart-profile reliability",
    )
    return Emailer(config).send_email(contract.subject, contract.plain_text_body, dry_run=args.dry_run, html_body=contract.html_body, plain_text=contract.plain_text_body, inline_images=contract.inline_images)


def _runner_failure_contract(*, subject: str, stage: str, error_summary: str, generated_at: str, body: str, remediation_command: str) -> Any:
    payload = {
        "profile": "run_premarket",
        "stage": stage,
        "error_summary": error_summary,
        "scanner_ran": "unknown",
        "preview_occurred": False,
        "place_occurred": False,
        "production_endpoint_used": False,
        "live_orders_placed": 0,
        "next_command": remediation_command,
        "errors": [error_summary],
        "warnings": [],
    }
    return build_contract(
        email_kind="failure_alert",
        subject=subject,
        hero_title="Qavorel Alert",
        hero_subtitle=f"Failed closed at stage: {stage}",
        generated_at=generated_at,
        summary_metrics=[
            {"label": "Stage", "value": stage},
            {"label": "Broker Preview", "value": "false"},
            {"label": "Broker Place", "value": "false"},
            {"label": "Live Orders", "value": 0},
        ],
        main_sections=[
            EmailSection("Failure Details", failure_card(payload), text=body, section_id="failure_details"),
            EmailSection("Remediation", f"<pre>{escape(remediation_command)}</pre>", text=f"Run: {remediation_command}", section_id="remediation"),
        ],
        source_confidence={
            "quote": {"provider": "not evaluated", "freshness": "not evaluated", "fetched_at": "not evaluated"},
            "news": {"provider": "not evaluated", "status": "not evaluated", "gate_impact": "not evaluated"},
            "setup": {"source": "not evaluated", "plan_source": "not evaluated"},
            "broker": {"production_endpoint_used": False, "live_orders_placed": 0},
        },
        safety_status={"failed_closed": True, "production_endpoint_used": False, "live_orders_placed": 0, "broker_place_ran": False},
        report_status=report_status_from_payload(payload, attachments_enabled=False),
        attachments_enabled=False,
    )


def _print_smart_profile_list() -> None:
    print(f"{PRODUCT_BRAND} Smart Profiles")
    for profile in list_profiles():
        lock = " locked" if profile.locked else ""
        print(f"- {profile.profile_name}: {profile.execution_mode}{lock} - {profile.description}")


def _maybe_run_finnhub_paper_pipeline(config: dict[str, Any], args: argparse.Namespace, digest_result: Any, run_id: str) -> dict[str, Any]:
    if not bool(getattr(args, "finnhub_paper_ready_now", False)):
        return {}
    from projects.alphahunter.trading.finnhub_paper_pipeline import run_finnhub_paper_pipeline

    digest_json_path = getattr(digest_result, "json_path", None)
    pipeline_config = dict(config)
    pipeline_config["_run_profile"] = str(getattr(args, "smart_profile", None) or "paper-5")
    if getattr(args, "finnhub_paper_slippage_bps", None) is not None:
        pipeline_config["slippage_bps"] = float(args.finnhub_paper_slippage_bps)
    payload = run_finnhub_paper_pipeline(
        pipeline_config,
        digest_json_path=digest_json_path,
        run_id=run_id,
        quantity=getattr(args, "finnhub_paper_quantity", None),
        max_orders=getattr(args, "finnhub_paper_max_orders", None) or 5,
        watchlist=getattr(args, "watchlist", None) or config.get("watchlist"),
        watchlist_file=getattr(args, "watchlist_file", None) or config.get("watchlist_file"),
        allow_unscored_fallback_pools=bool(getattr(args, "allow_unscored_fallback_pools", False)),
    )
    print(f"Finnhub paper session: {payload.get('placed_count', 0)} simulated buy(s), status={payload.get('status')}")
    print("Orders: projects/alphahunter/output/trading/finnhub_paper/latest_finnhub_paper_orders.json")
    print("Performance: projects/alphahunter/output/trading/finnhub_paper/latest_finnhub_paper_performance.html")
    return payload


def _finnhub_paper_log_fields(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "finnhub_paper_enabled": True,
        "finnhub_paper_status": payload.get("status"),
        "finnhub_paper_placed_count": int(payload.get("placed_count") or 0),
        "etrade_called": False,
        "live_orders_placed": 0,
        "production_endpoint_used": False,
        "finnhub_paper_output_paths": payload.get("output_paths", {}),
    }


def _finnhub_paper_utility_requested(args: argparse.Namespace) -> bool:
    return bool(
        getattr(args, "finnhub_paper_refresh", False)
        or getattr(args, "finnhub_paper_performance", False)
        or getattr(args, "finnhub_paper_close", None)
        or getattr(args, "finnhub_paper_close_all", False)
    )


def _run_finnhub_paper_utility(config: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    from projects.alphahunter.trading.finnhub_paper_pipeline import run_finnhub_paper_refresh
    from projects.alphahunter.trading.finnhub_paper_report import render_text_summary, write_performance_report

    close_tickers = []
    raw_close = getattr(args, "finnhub_paper_close", None)
    if raw_close:
        close_tickers = [item.strip().upper() for item in str(raw_close).split(",") if item.strip()]
    if getattr(args, "finnhub_paper_refresh", False) or close_tickers or getattr(args, "finnhub_paper_close_all", False):
        result = run_finnhub_paper_refresh(
            close_tickers=close_tickers,
            close_all=bool(getattr(args, "finnhub_paper_close_all", False)),
            apply_exits=True,
            config={"slippage_bps": getattr(args, "finnhub_paper_slippage_bps", None)} if getattr(args, "finnhub_paper_slippage_bps", None) is not None else None,
        )
        print(f"Finnhub paper refresh: {result.get('closed_count', 0)} position(s) closed")
        print("Performance: projects/alphahunter/output/trading/finnhub_paper/latest_finnhub_paper_performance.html")
        return {"status": "completed", "failed_count": 0, "placed_count": 0, "output_paths": result.get("output_paths", {})}
    report = write_performance_report()
    print(render_text_summary(report), end="")
    print("JSON: projects/alphahunter/output/trading/finnhub_paper/latest_finnhub_paper_performance.json")
    print("HTML: projects/alphahunter/output/trading/finnhub_paper/latest_finnhub_paper_performance.html")
    return {"status": "completed", "failed_count": 0, "placed_count": 0, "output_paths": report.get("output_paths", {})}


def _maybe_run_sandbox_paper_pipeline(config: dict[str, Any], args: argparse.Namespace, digest_result: Any, run_id: str) -> dict[str, Any]:
    if not bool(getattr(args, "sandbox_paper_ready_now", False)):
        return {}
    from projects.alphahunter.trading.sandbox_paper_pipeline import run_sandbox_paper_pipeline

    digest_json_path = getattr(digest_result, "json_path", None)
    pipeline_config = dict(config)
    pipeline_config["allow_sandbox_with_news_unavailable"] = bool(getattr(args, "allow_sandbox_with_news_unavailable", False))
    pipeline_config["allow_sandbox_with_severe_negative_news"] = bool(getattr(args, "allow_sandbox_with_severe_negative_news", False))
    payload = run_sandbox_paper_pipeline(
        pipeline_config,
        digest_json_path=digest_json_path,
        run_id=run_id,
        quantity=getattr(args, "sandbox_paper_quantity", None),
        max_orders=getattr(args, "sandbox_paper_max_orders", None),
        preview_only=bool(getattr(args, "sandbox_paper_preview_only", False)),
        confirm_place=bool(getattr(args, "confirm_sandbox_batch_place", False)),
        send_email=bool(getattr(args, "send_sandbox_order_email", False)),
        cancel_after_place=bool(getattr(args, "cancel_sandbox_orders_after_place", False)),
        sections=getattr(args, "sandbox_paper_sections", "sp500,emerging,market"),
        source=getattr(args, "sandbox_paper_source", "fresh-run-ready-now"),
        dry_run=bool(getattr(args, "dry_run", False)),
        exclude_existing_positions=bool(getattr(args, "sandbox_paper_exclude_existing_positions", False)),
        allow_partial_execution_batch=not bool(getattr(args, "require_full_execution_batch", False)),
        require_full_execution_batch=bool(getattr(args, "require_full_execution_batch", False)),
        allow_unscored_fallback_pools=bool(getattr(args, "allow_unscored_fallback_pools", False)),
        watchlist=getattr(args, "watchlist", None) or config.get("watchlist"),
        watchlist_file=getattr(args, "watchlist_file", None) or config.get("watchlist_file"),
    )
    return payload


def _maybe_run_production_preview_pipeline(config: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    if not bool(getattr(args, "production_preview_only", False)):
        return {}
    from projects.alphahunter.trading.production_preview_pipeline import run_production_preview_pipeline

    digest_path = Path("projects/alphahunter/output/automation/digests/latest_email_digest.json")
    source = str(getattr(args, "prod_preview_source", "fresh-run-ready-now") or "fresh-run-ready-now")
    if bool(getattr(args, "prod_preview_from_latest", False)):
        source = "latest-ready-now"
    payload = run_production_preview_pipeline(
        config,
        digest_json_path=digest_path,
        source=source,
        max_candidates=int(getattr(args, "prod_preview_max_candidates", None) or getattr(args, "production_preview_max_previews", None) or 1),
        quantity=int(getattr(args, "prod_preview_quantity", 1) or 1),
        symbol=getattr(args, "prod_preview_symbol", None),
        send_email=not bool(getattr(args, "prod_preview_no_email", False)),
        dry_run=bool(getattr(args, "dry_run", False)),
        preflight_payload=config.get("_production_preview_preflight") if isinstance(config.get("_production_preview_preflight"), dict) else None,
        profile_name=str(getattr(args, "production_preview_profile", None) or "prod-preview-1"),
        allow_news_unavailable=bool(getattr(args, "allow_prod_preview_with_news_unavailable", False)),
    )
    return payload


def _production_preview_log_fields(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "production_preview_only": True,
        "production_preview_status": payload.get("status"),
        "production_preview_count": int(payload.get("preview_succeeded_count") or 0),
        "production_preview_ticker": (payload.get("ticket") or {}).get("ticker") if isinstance(payload.get("ticket"), dict) else None,
        "production_place_called": False,
        "live_orders_placed": 0,
        "production_preview_output_paths": payload.get("output_paths", {}),
        "production_preview_email_sent": bool((payload.get("email_result") or {}).get("sent")) if isinstance(payload.get("email_result"), dict) else False,
    }


def _sandbox_paper_utility_requested(args: argparse.Namespace) -> bool:
    return bool(
        getattr(args, "sandbox_paper_list_orders", False)
        or getattr(args, "sandbox_paper_list_positions", False)
        or getattr(args, "sandbox_paper_portfolio_performance", False)
        or getattr(args, "sandbox_paper_portfolio_attribution", False)
        or getattr(args, "sandbox_paper_learning_report", False)
        or getattr(args, "sandbox_paper_refresh_outcomes", False)
        or getattr(args, "sandbox_paper_sell", None)
    )


def _run_sandbox_paper_utility(config: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    if getattr(args, "sandbox_paper_list_orders", False):
        from projects.alphahunter.trading.sandbox_paper_list import list_sandbox_orders

        result = list_sandbox_orders()
        print(f"Sandbox paper orders: {result.get('local_order_count', 0)} local row(s)")
        return {"status": "completed", "ticket_count": result.get("local_order_count", 0), "placed_count": 0, "preview_succeeded_count": 0, "failed_count": 0, "output_paths": {"orders_html": "projects/alphahunter/output/trading/sandbox_paper/latest_sandbox_order_list.html"}}
    if getattr(args, "sandbox_paper_list_positions", False):
        from projects.alphahunter.trading.sandbox_paper_list import list_sandbox_positions

        result = list_sandbox_positions()
        print(f"Sandbox paper positions: {len(result.get('positions', []))} row(s)")
        if not (
            getattr(args, "sandbox_paper_portfolio_performance", False)
            or getattr(args, "sandbox_paper_portfolio_attribution", False)
            or getattr(args, "sandbox_paper_learning_report", False)
            or getattr(args, "sandbox_paper_refresh_outcomes", False)
            or getattr(args, "sandbox_paper_sell", None)
        ):
            return {"status": "completed", "ticket_count": len(result.get("positions", [])), "placed_count": 0, "preview_succeeded_count": 0, "failed_count": 0, "output_paths": {"positions_html": "projects/alphahunter/output/trading/sandbox_paper/latest_sandbox_positions.html"}}
    if getattr(args, "sandbox_paper_portfolio_performance", False) or getattr(args, "sandbox_paper_portfolio_attribution", False):
        from projects.alphahunter.trading.sandbox_portfolio_attribution import build_portfolio_attribution

        result = build_portfolio_attribution()
        portfolio = result.get("portfolio", {}) if isinstance(result.get("portfolio"), dict) else {}
        print(f"Sandbox portfolio P/L: {portfolio.get('total_unrealized_pnl')} ({portfolio.get('total_return_pct')}%)")
        if not (
            getattr(args, "sandbox_paper_learning_report", False)
            or getattr(args, "sandbox_paper_refresh_outcomes", False)
            or getattr(args, "sandbox_paper_sell", None)
        ):
            return {"status": "completed", "ticket_count": len(result.get("positions", [])), "placed_count": 0, "preview_succeeded_count": 0, "failed_count": 0, "output_paths": {"attribution_html": "projects/alphahunter/output/trading/sandbox_paper/latest_portfolio_attribution.html"}}
    if getattr(args, "sandbox_paper_refresh_outcomes", False):
        from projects.alphahunter.trading.sandbox_outcome_tracker import refresh_sandbox_outcomes

        result = refresh_sandbox_outcomes()
        print(f"Sandbox outcomes refreshed: {len(result.get('outcomes', []))} open position(s)")
        if not (getattr(args, "sandbox_paper_learning_report", False) or getattr(args, "sandbox_paper_sell", None)):
            return {"status": "completed", "ticket_count": len(result.get("outcomes", [])), "placed_count": 0, "preview_succeeded_count": 0, "failed_count": 0, "output_paths": {"outcomes_html": "projects/alphahunter/output/trading/sandbox_paper/latest_sandbox_outcomes.html"}}
    if getattr(args, "sandbox_paper_learning_report", False):
        from projects.alphahunter.trading.sandbox_learning_report import build_portfolio_learning_report

        result = build_portfolio_learning_report()
        print(f"Sandbox learning report generated for {len(result.get('pl_attribution', []))} open position(s)")
        if not getattr(args, "sandbox_paper_sell", None):
            return {"status": "completed", "ticket_count": len(result.get("pl_attribution", [])), "placed_count": 0, "preview_succeeded_count": 0, "failed_count": 0, "output_paths": {"learning_html": "projects/alphahunter/output/trading/sandbox_paper/latest_portfolio_learning_report.html"}}
    from projects.alphahunter.trading.sandbox_paper_sell import run_sandbox_paper_sell

    sell_tickers = getattr(args, "sandbox_paper_sell", "")
    if str(sell_tickers) == "__ALL__":
        sell_tickers = _open_sandbox_position_tickers()
        if not sell_tickers:
            return {"status": "completed", "ticket_count": 0, "placed_count": 0, "preview_succeeded_count": 0, "failed_count": 0, "warnings": ["No open local sandbox-paper positions found to sell."]}
    result = run_sandbox_paper_sell(
        config,
        tickers=sell_tickers,
        sell_all=bool(getattr(args, "sandbox_paper_sell_all", False)),
        sell_quantity=getattr(args, "sandbox_paper_sell_quantity", None),
        sell_percent=getattr(args, "sandbox_paper_sell_percent", None),
        limit_source=getattr(args, "sandbox_paper_sell_limit_source", "current-price"),
        manual_limit_price=getattr(args, "sandbox_paper_sell_limit_price", None),
        preview_only=bool(getattr(args, "sandbox_paper_sell_preview_only", False)),
        confirm_sell=bool(getattr(args, "confirm_sandbox_sell", False)),
        send_email=bool(getattr(args, "send_sandbox_sell_email", False)),
        cancel_after_place=bool(getattr(args, "cancel_sandbox_sell_after_place", False)),
        source=getattr(args, "sandbox_paper_sell_source", "local-ledger"),
        dry_run=bool(getattr(args, "dry_run", False)),
    )
    print(f"Sandbox paper sell: {result.get('placed_count', 0)} placed, {result.get('preview_succeeded_count', 0)} previewed")
    return result


def _open_sandbox_position_tickers() -> str:
    from projects.alphahunter.trading.sandbox_paper_ledger import compute_positions

    tickers: list[str] = []
    for item in compute_positions():
        try:
            quantity = float(item.get("net_quantity") or 0)
        except (TypeError, ValueError):
            quantity = 0
        ticker = str(item.get("ticker") or "").strip().upper()
        if ticker and quantity > 0:
            tickers.append(ticker)
    return ",".join(sorted(set(tickers)))


def _sandbox_paper_email_only(args: argparse.Namespace) -> bool:
    return bool(getattr(args, "sandbox_paper_ready_now", False) and not getattr(args, "send_digest_test", False))


def _sandbox_paper_log_fields(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "sandbox_paper_ready_now_enabled": True,
        "sandbox_paper_status": payload.get("status"),
        "sandbox_paper_quantity": payload.get("quantity"),
        "sandbox_paper_ticket_count": payload.get("ticket_count"),
        "sandbox_paper_preview_succeeded_count": payload.get("preview_succeeded_count"),
        "sandbox_paper_placed_count": payload.get("placed_count"),
        "sandbox_paper_failed_count": payload.get("failed_count"),
        "sandbox_paper_production_endpoint_used": bool(payload.get("production_endpoint_used")),
        "sandbox_paper_live_orders_placed": int(payload.get("live_orders_placed") or 0),
        "sandbox_paper_output_paths": payload.get("output_paths", {}),
        "sandbox_paper_email_sent": bool((payload.get("email_result") or {}).get("sent")) if isinstance(payload.get("email_result"), dict) else False,
        "sandbox_paper_email_error": (payload.get("email_result") or {}).get("error_message") if isinstance(payload.get("email_result"), dict) else None,
    }


def _email_verbosity(args: argparse.Namespace) -> str:
    if bool(getattr(args, "email_full", False)):
        return "full"
    if bool(getattr(args, "email_standard", False)):
        return "standard"
    return "compact"


def _news_catalyst_config(args: argparse.Namespace, provider_mode: str) -> Any:
    return config_from_args(args, provider_mode=provider_mode)


def _latest_digest_candidate_rows(path: Path) -> list[dict[str, Any]]:
    payload = _read_json_file(path)
    rows: list[dict[str, Any]] = []
    for section in payload.get("sections", []) if isinstance(payload.get("sections"), list) else []:
        if not isinstance(section, dict):
            continue
        for item in section.get("items", []) if isinstance(section.get("items"), list) else []:
            if isinstance(item, dict) and item.get("ticker"):
                rows.append(dict(item))
    return rows


def _ensure_sp500_top5_outputs(args: argparse.Namespace, config: dict[str, Any], warnings: list[str]) -> dict[str, Any]:
    try:
        if bool(getattr(args, "nightly_sp500", False)) or bool(config.get("_sp500_nightly_enabled")):
            result = run_sp500_nightly_outputs(
                args.core_watchlist_config or config.get("core_watchlist_config_file"),
                top_movers=int(getattr(args, "sp500_top_movers", None) or config.get("_sp500_top_movers") or 5),
                top_picks=int(getattr(args, "sp500_top_picks", None) or args.sp500_top_n or config.get("_sp500_top_picks") or 5),
                emerging_enabled=_emerging_enabled(args, True),
                emerging_top_n=int(getattr(args, "emerging_top_n", None) or config.get("_emerging_top_n") or 5),
                emerging_universe=getattr(args, "emerging_universe", None) or config.get("_emerging_universe") or "market",
                emerging_config_path=config.get("emerging_leaders_config_file"),
                legacy_markdown_reports=bool(getattr(args, "legacy_markdown_reports", False)),
                live_gainers_enabled=not bool(getattr(args, "disable_live_gainers", False)),
                provider_mode=str(getattr(args, "provider_mode", None) or config.get("_provider_mode") or "cache-first"),
                seed_gainer_tickers=getattr(args, "seed_gainer_tickers", None) or config.get("_seed_gainer_tickers") or "",
                max_live_gainer_provider_calls=int(getattr(args, "max_live_gainer_provider_calls", None) or config.get("_max_live_gainer_provider_calls") or getattr(args, "max_fmp_calls", None) or 25),
                progress=bool(getattr(args, "progress", False)),
                news_catalyst_config=_news_catalyst_config(args, str(getattr(args, "provider_mode", None) or config.get("_provider_mode") or "cache-first")),
                provider_config=config,
                watchlist=getattr(args, "watchlist", None) or config.get("watchlist"),
                watchlist_file=getattr(args, "watchlist_file", None) or config.get("watchlist_file"),
            )
        else:
            result = run_sp500_top5(
                args.core_watchlist_config or config.get("core_watchlist_config_file"),
                top_n=int(args.sp500_top_n or 5),
                legacy_markdown_reports=bool(getattr(args, "legacy_markdown_reports", False)),
            )
        _ensure_supporting_html_reports()
    except Exception as exc:
        from projects.alphahunter.nightly.core_watchlist.nightly_bootstrap import NightlyBootstrapError

        if isinstance(exc, NightlyBootstrapError):
            raise
        warnings.append(f"S&P 500 selection failed: {type(exc).__name__}: {exc}")
        return {}
    summary = result.get("summary", {}) if isinstance(result.get("summary"), dict) else {}
    selected = summary.get("top_picks_complete_count", summary.get("candidates_selected", 0))
    requested = int(getattr(args, "sp500_top_picks", None) or args.sp500_top_n or 5)
    if selected < requested:
        warnings.append(f"S&P 500 selected {selected} complete pick(s); fewer than requested because saved local analysis was limited.")
    return result


def _ensure_supporting_html_reports() -> None:
    for html_path, markdown_path, title in [
        (
            "projects/alphahunter/output/nightly/research_plans/latest_research_plans.html",
            "projects/alphahunter/output/nightly/research_plans/latest_research_plans.md",
            RESEARCH_PLANS_NAME,
        ),
        (
            "projects/alphahunter/output/nightly/research_plans/research_plan_validation.html",
            "projects/alphahunter/output/nightly/research_plans/research_plan_validation.md",
            "Qavorel Research Plan Validation",
        ),
        (
            "projects/alphahunter/output/nightly/research_plans/research_plan_quality.html",
            "projects/alphahunter/output/nightly/research_plans/research_plan_quality.md",
            "Qavorel Research Plan Quality",
        ),
        (
            "projects/alphahunter/output/nightly/research_plans/research_setup_quality.html",
            "projects/alphahunter/output/nightly/research_plans/research_setup_quality.md",
            "Qavorel Research Setup Quality",
        ),
        (
            "projects/alphahunter/output/nightly/core_watchlist/latest_core_watchlist.html",
            "projects/alphahunter/output/nightly/core_watchlist/latest_core_watchlist.md",
            CORE_50_NAME,
        ),
    ]:
        html_file = resolve_path(html_path)
        if html_file.exists():
            continue
        markdown_file = resolve_path(markdown_path)
        if not markdown_file.exists():
            continue
        html_file.parent.mkdir(parents=True, exist_ok=True)
        html_file.write_text(_text_report_to_html(brand_text(markdown_file.read_text(encoding="utf-8", errors="replace")), title), encoding="utf-8")


def _text_report_to_html(text: str, title: str) -> str:
    return (
        "<!doctype html><html><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        f"<title>{escape(title)}</title>"
        "<style>body{font-family:Arial,sans-serif;background:#f6f8fb;color:#111827;padding:24px}"
        "main{max-width:980px;margin:auto;background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:18px}"
        "pre{white-space:pre-wrap;line-height:1.45}</style></head><body><main>"
        f"<h1>{escape(title)}</h1><pre>{escape(text)}</pre>"
        "</main></body></html>"
    )


def _maybe_package_attachments(args: argparse.Namespace, config: dict[str, Any], sp500_mode: bool, sp500_nightly_mode: bool, started_at: str) -> dict[str, Any]:
    if bool(getattr(args, "_attach_reports_explicit", False)) and not bool(getattr(args, "_no_report_attachments_explicit", False)):
        args.attach_reports = True
        args.no_report_attachments = False
    attach_reports = bool(args.attach_reports or ((sp500_mode or sp500_nightly_mode) and not args.no_report_attachments))
    if args.no_report_attachments:
        attach_reports = False
    digest_config = load_digest_config(args.digest_config or config.get("email_digest", {}).get("config_file"))
    if args.no_report_attachments:
        email_attachments = digest_config.setdefault("email_attachments", {})
        if isinstance(email_attachments, dict):
            email_attachments["enabled"] = False
    digest_config["_emerging_leaders_enabled"] = _emerging_enabled(args, sp500_nightly_mode)
    return build_attachment_manifest(
        digest_config,
        sp500_mode=sp500_mode,
        sp500_nightly_mode=sp500_nightly_mode,
        attach_reports=attach_reports,
        attach_interactive_report=True if args.attach_interactive_report else None,
        attach_markdown_report=True if args.attach_markdown_report else None,
        attach_json_summary=True if args.attach_json_summary else None,
        run_date=started_at[:10],
    )


def _apply_attachment_manifest_to_digest(digest_result: Any, manifest: dict[str, Any]) -> None:
    if not digest_result or not manifest:
        return
    if _readiness_blocked(digest_result):
        return
    digest_result.html = inject_attachment_manifest_into_html(str(digest_result.html or ""), manifest)
    digest_result.text = inject_attachment_manifest_into_text(str(digest_result.text or ""), manifest)
    for value, content in (
        (getattr(digest_result, "html_path", None), digest_result.html),
        (getattr(digest_result, "preview_path", None), digest_result.html),
        (getattr(digest_result, "text_path", None), digest_result.text),
    ):
        if not value or not content:
            continue
        path = Path(str(value))
        if path.exists():
            path.write_text(content, encoding="utf-8")
    try:
        run_email_readability_quality(write_outputs=True)
    except Exception:
        pass


def _attachment_log_fields(manifest: dict[str, Any]) -> dict[str, Any]:
    attachments = manifest.get("attachments", []) if isinstance(manifest.get("attachments"), list) else []
    added = [item for item in attachments if item.get("attached")]
    inline_images = manifest.get("inline_images", []) if isinstance(manifest.get("inline_images"), list) else []
    embedded_inline = [item for item in inline_images if item.get("embedded")]
    return {
        "attachments_enabled": bool(manifest.get("attachments_enabled")),
        "attachments_added": [item.get("filename") for item in added],
        "inline_images_added": [item.get("content_id") for item in embedded_inline],
        "attachment_total_bytes": manifest.get("total_size_bytes", 0),
        "attachment_errors": manifest.get("errors", []),
        "attachment_manifest_path": manifest.get("manifest_path"),
    }


def _sp500_log_fields(args: argparse.Namespace, enabled: bool) -> dict[str, Any]:
    payload = _read_json_file(resolve_path("projects/alphahunter/output/nightly/core_watchlist/latest_sp500_top_picks_summary.json")) if enabled else {}
    if not payload and enabled:
        payload = _read_json_file(resolve_path("projects/alphahunter/output/nightly/core_watchlist/latest_sp500_top5_summary.json"))
    movers = _read_json_file(resolve_path("projects/alphahunter/output/nightly/sp500_movers/latest_sp500_movers_summary.json")) if enabled else {}
    emerging = _read_json_file(resolve_path("projects/alphahunter/output/nightly/emerging_leaders/latest_emerging_leaders_summary.json")) if enabled else {}
    live_gainers = _read_json_file(resolve_path("projects/alphahunter/output/nightly/live_gainers/latest_gainer_discovery_summary.json")) if enabled else {}
    news = _read_json_file(resolve_path("projects/alphahunter/output/nightly/news_catalysts/latest_news_summary.json")) if enabled else {}
    nightly = bool(getattr(args, "nightly_sp500", False))
    emerging_enabled = _emerging_enabled(args, nightly)
    return {
        "sp500_mode_enabled": bool(enabled),
        "run_profile": "sp500-nightly" if nightly else ("sp500-top5" if enabled else None),
        "smart_defaults_applied": bool(nightly),
        "sp500_nightly_mode_enabled": nightly,
        "sp500_top_n": int(args.sp500_top_n or 5) if enabled else None,
        "top_movers_count": movers.get("movers_selected") if nightly else None,
        "top_picks_requested": int(getattr(args, "sp500_top_picks", None) or args.sp500_top_n or 5) if enabled else None,
        "top_picks_complete_count": payload.get("complete_setup_count", payload.get("candidates_selected")) if enabled else None,
        "top_picks_pending_count": payload.get("pending_candidate_count") if enabled else None,
        "picks_requested": int(getattr(args, "sp500_top_picks", None) or args.sp500_top_n or 5) if enabled else None,
        "picks_complete_count": payload.get("complete_setup_count", payload.get("candidates_selected")) if enabled else None,
        "picks_selected": payload.get("deep_dive_tickers", []) if enabled else [],
        "pick_candidate_pool_size": payload.get("pick_candidate_pool_size") if enabled else None,
        "pick_gate_rejected_count": payload.get("pick_gate_rejected_count") if enabled else None,
        "pick_gate_top_reasons": payload.get("pick_gate_top_reasons", {}) if enabled else {},
        "research_plan_repair_attempted": payload.get("research_plan_repair_attempted") if enabled else None,
        "research_plan_repair_success_count": payload.get("research_plan_repair_success_count") if enabled else None,
        "research_plan_repair_failed_count": payload.get("research_plan_repair_failed_count") if enabled else None,
        "relative_strength_benchmark_available": payload.get("relative_strength_benchmark_available") if enabled else None,
        "volume_confirmation_fallback_used": payload.get("volume_confirmation_fallback_used") if enabled else None,
        "zero_picks_reason": payload.get("zero_picks_reason") if enabled else None,
        "movers_tickers": movers.get("movers_tickers", []) if nightly else [],
        "live_gainers_enabled": not bool(getattr(args, "disable_live_gainers", False)) if nightly else False,
        "live_gainers_provider_source": live_gainers.get("provider_source") if nightly else None,
        "live_gainers_symbols_considered": live_gainers.get("symbols_considered") if nightly else None,
        "live_sp500_gainer_tickers": live_gainers.get("sp500_gainer_tickers", []) if nightly else [],
        "live_market_gainer_tickers": live_gainers.get("market_gainer_tickers", []) if nightly else [],
        "manual_seed_gainer_tickers": live_gainers.get("manual_seed_tickers", []) if nightly else [],
        "live_gainer_provider_calls_made": live_gainers.get("provider_calls_made", 0) if nightly else 0,
        "live_gainer_fmp_calls_made": live_gainers.get("fmp_calls_made", 0) if nightly else 0,
        "news_catalyst_check_enabled": not bool(getattr(args, "disable_news_catalyst_check", False)) if enabled else False,
        "news_provider_used": getattr(args, "news_provider", "auto") if enabled else None,
        "news_tickers_checked": news.get("tickers_checked") if enabled else None,
        "news_provider_calls_made": news.get("news_provider_calls_made", 0) if enabled else 0,
        "latest_news_checked_count": news.get("latest_news_checked_count") if enabled else None,
        "news_unavailable_count": news.get("news_unavailable_count") if enabled else None,
        "news_stale_count": news.get("news_stale_count") if enabled else None,
        "news_blocked_count": news.get("news_blocked_count") if enabled else None,
        "picks_tickers": payload.get("deep_dive_tickers", []) if enabled else [],
        "pending_watchlist_tickers": payload.get("pending_watchlist_tickers", []) if enabled else [],
        "emerging_leaders_enabled": bool(emerging_enabled),
        "emerging_leaders_default_enabled": bool(nightly and emerging_enabled),
        "emerging_top_n_requested": int(getattr(args, "emerging_top_n", None) or 5) if emerging_enabled else 0,
        "emerging_candidates_considered": emerging.get("emerging_candidates_considered") if emerging_enabled else None,
        "emerging_complete_count": emerging.get("emerging_complete_count") if emerging_enabled else None,
        "emerging_selected_tickers": emerging.get("emerging_selected_tickers", []) if emerging_enabled else [],
        "emerging_rejected_count": emerging.get("emerging_rejected_count") if emerging_enabled else None,
        "emerging_top_rejection_reasons": emerging.get("emerging_top_rejection_reasons", {}) if emerging_enabled else {},
        "emerging_report_attached": bool(emerging_enabled),
        "emerging_provider_calls_made": emerging.get("provider_calls_made", 0) if emerging_enabled else 0,
        "emerging_fmp_calls_made": emerging.get("fmp_calls_made", 0) if emerging_enabled else 0,
        "html_reports_generated": True if enabled else None,
        "markdown_reports_generated": bool(getattr(args, "legacy_markdown_reports", False)) if enabled else None,
        "core_watchlist_used": bool(enabled or getattr(args, "core_watchlist", False)),
        "candidates_considered": payload.get("candidates_considered"),
        "candidates_selected_for_deep_dive": payload.get("candidates_selected"),
        "deep_dive_tickers": payload.get("deep_dive_tickers", []),
        "full_sp500_analysis_requested": bool(getattr(args, "sp500_full", False)),
        "full_core_watchlist_analysis_requested": bool(getattr(args, "core_watchlist_full", False)),
    }


def _finish(
    config: dict[str, Any],
    started_at: str,
    calendar: dict[str, Any],
    command_result: dict[str, Any],
    report_paths: dict[str, Path],
    email_result: dict[str, Any],
    status: str,
    warnings: list[str],
    errors: list[str],
    digest_info: dict[str, Any] | None = None,
    *,
    run_id: str | None = None,
    provider_mode: str | None = None,
) -> int:
    finished_at = _utc_now()
    log = AutomationLog(
        automation_name=config["automation_name"],
        started_at=started_at,
        finished_at=finished_at,
        timezone=config["timezone"],
        date=calendar["date"],
        is_trading_day=calendar["is_trading_day"],
        skip_reason=calendar.get("skip_reason"),
        scanner_command=config["scanner_command"],
        scanner_success=bool(command_result.get("success")),
        scanner_exit_code=command_result.get("exit_code"),
        scanner_duration_seconds=command_result.get("duration_seconds"),
        report_paths={key: str(path) for key, path in report_paths.items()},
        email_enabled=bool(config["email"].get("enabled", True)),
        email_dry_run=bool(email_result.get("dry_run")),
        email_sent=bool(email_result.get("sent")),
        email_error=email_result.get("error_message"),
        status=status,
        warnings=warnings,
        errors=errors,
    ).to_dict()
    if digest_info:
        log.update(digest_info)
    if run_id:
        log["run_id"] = run_id
    if provider_mode:
        log["provider_mode"] = provider_mode
    log["current_stage"] = "completed" if status in SUCCESS_STATUSES else "failed"
    log["heartbeat_at"] = finished_at
    scanner_invoked = bool(command_result.get("started_at") or command_result.get("exit_code") is not None or command_result.get("success"))
    if scanner_invoked:
        log["scanner_invoked"] = True
    else:
        log.setdefault("scanner_invoked", False)
    log.setdefault("provider_calls_made", 0 if provider_mode == "local-outputs-only" else None)
    log.setdefault("fmp_calls_made", 0 if provider_mode == "local-outputs-only" else None)
    if log.get("scanner_invoked") and provider_mode != "local-outputs-only":
        log.update(_provider_runtime_log_fields(config, provider_mode or str(log.get("provider_mode") or "unknown"), started_at=started_at))
    paths = write_automation_log(config, log)
    heartbeat_path = resolve_path(config["automation_output_dir"]) / "heartbeat.json"
    _write_automation_heartbeat(
        heartbeat_path,
        started_at,
        run_id or started_at,
        log["current_stage"],
        provider_mode or str(log.get("provider_mode") or "unknown"),
        scanner_invoked=bool(log.get("scanner_invoked", False)),
    )
    try:
        heartbeat_payload = json.loads(heartbeat_path.read_text(encoding="utf-8"))
        heartbeat_payload.update({"status": log["current_stage"], "finished_at": finished_at, "errors": errors, "warnings": warnings})
        heartbeat_path.write_text(json.dumps(heartbeat_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    except Exception:
        pass
    if log.get("scanner_invoked") and log["current_stage"] == "failed":
        _mark_scanner_heartbeat_failed(config, finished_at, errors)
    elif not log.get("scanner_invoked"):
        _mark_scanner_heartbeat_not_invoked(config, finished_at, provider_mode or str(log.get("provider_mode") or "local-outputs-only"))
    ops_paths = finalize_ops_run(config, log, status)
    print(f"{PRODUCT_BRAND} automation status: {status}")
    print(f"Log: {paths['latest']}")
    if ops_paths.get("latest_health_md"):
        print(f"Health report: {ops_paths['latest_health_md']}")
    if errors:
        print(f"Errors: {'; '.join(errors)}")
    return 0 if status in SUCCESS_STATUSES else 1


def _report_paths(config: dict[str, Any]) -> dict[str, Path]:
    output_dir = resolve_path(config["nightly_output_dir"])
    return {
        "latest_report_markdown": output_dir / "latest_report.md",
        "latest_report_json": output_dir / "latest_report.json",
        "top_25_json": output_dir / "top_25.json",
        "run_log_json": output_dir / "run_log.json",
    }


def _maybe_retry_scanner_command(config: dict[str, Any], command_result: dict[str, Any], warnings: list[str]) -> None:
    context = config.get("_ops_context") or {}
    ops_config = context.get("ops_config") or {}
    retry_config = ops_config.get("retry", {})
    timeout_seconds = int(config.get("scanner_timeout_seconds", 0) or 0)
    duration = float(command_result.get("duration_seconds") or 0)
    error_text = str(command_result.get("error_message") or "").lower()
    timed_out = "timed out" in error_text or (timeout_seconds and duration >= timeout_seconds - 1)
    terminal_watchdog_failure = any(
        marker in error_text
        for marker in (
            "child heartbeat stale",
            "max runtime",
            "terminated after stale heartbeat",
            "killed after stale heartbeat",
        )
    )
    if not context.get("enabled") or command_result.get("success") or not retry_config.get("enabled", True):
        context["retry_status"] = {"status": "not_needed", "attempts": 1}
        return
    if not retry_config.get("retry_on_scanner_failure", True) or int(retry_config.get("max_attempts", 2)) < 2 or timed_out or terminal_watchdog_failure:
        if terminal_watchdog_failure:
            status = "skipped_watchdog_failure"
        elif timed_out:
            status = "skipped_timeout"
        else:
            status = "not_configured"
        context["retry_status"] = {"status": status, "attempts": 1}
        return
    warnings.append("scanner retry attempted")
    delay = float(retry_config.get("retry_delay_seconds", 60))
    if delay > 0:
        time.sleep(delay)
    retry_result = run_command(config["scanner_command"], timeout_seconds=timeout_seconds, cwd=str(resolve_path(".")))
    context["retry_status"] = {"status": "recovered" if retry_result.get("success") else "failed", "attempts": 2}
    command_result.clear()
    command_result.update(retry_result)


def _directional_signals_requested(args: argparse.Namespace) -> bool:
    return bool(
        getattr(args, "directional_signals", False)
        or brand_env_bool("ALPHAHUNTER_DIRECTIONAL_SIGNALS", False)
    )


def _append_scanner_flag(command: str, flag: str) -> str:
    if flag in command.split():
        return command
    return f"{command} {flag}".strip()


def _append_scanner_option(command: str, option: str, value: Any) -> str:
    parts = command.split()
    if option in parts:
        return command
    return f"{command} {option} {shlex.quote(str(value))}".strip()


def _decorate_scanner_command(command: str, args: argparse.Namespace, provider_mode: str) -> str:
    if provider_mode != "local-outputs-only":
        command = _append_scanner_option(command, "--provider-mode", provider_mode)
    if args.provider_timeout_seconds:
        command = _append_scanner_option(command, "--provider-timeout-seconds", args.provider_timeout_seconds)
    if args.max_fmp_calls is not None:
        command = _append_scanner_option(command, "--max-fmp-calls", args.max_fmp_calls)
    if args.progress:
        command = _append_scanner_flag(command, "--progress")
    if args.verbose_provider:
        command = _append_scanner_flag(command, "--verbose-provider")
    if getattr(args, "allow_unstable_fmp", False):
        command = _append_scanner_flag(command, "--allow-unstable-fmp")
    if getattr(args, "core_watchlist_config", None):
        command = _append_scanner_option(command, "--core-watchlist-config", args.core_watchlist_config)
    if getattr(args, "core_watchlist_size", None):
        command = _append_scanner_option(command, "--core-watchlist-size", args.core_watchlist_size)
    if getattr(args, "rebuild_core_watchlist", False):
        command = _append_scanner_flag(command, "--rebuild-core-watchlist")
    return command


def _provider_mode_for_command(args: argparse.Namespace, config: dict[str, Any]) -> str:
    if getattr(args, "earnings_date", None):
        value = args.provider_mode or get_env("ALPHAHUNTER_PROVIDER_MODE")
        if value:
            return str(value)
        return str((config.get("provider_runtime", {}) if isinstance(config.get("provider_runtime", {}), dict) else {}).get("default_provider_mode", "cache-first"))
    if args.preview_digest or args.preview_interactive_report or args.send_digest_test:
        value = args.provider_mode or get_env("ALPHAHUNTER_PROVIDER_MODE")
        if bool(getattr(args, "_provider_mode_explicit", False)) or bool(getattr(args, "smart_profile", None)):
            if value:
                return str(value)
        env_value = get_env("ALPHAHUNTER_PROVIDER_MODE")
        if env_value:
            return str(env_value)
        if bool(getattr(args, "smart_profile", None)) and value:
            return str(value)
        return "local-outputs-only"
    if args.report_copy_check or args.strict_report_copy_check or args.skip_scanner_use_latest:
        return "local-outputs-only"
    value = args.provider_mode or get_env("ALPHAHUNTER_PROVIDER_MODE")
    if value:
        return str(value)
    return str((config.get("provider_runtime", {}) if isinstance(config.get("provider_runtime", {}), dict) else {}).get("default_provider_mode", "cache-first"))


def _option_explicit(argv: list[str], option: str) -> bool:
    return any(str(token) == option or str(token).startswith(option + "=") for token in argv)


def _max_runtime_seconds(args: argparse.Namespace, config: dict[str, Any]) -> int | None:
    if args.max_runtime_minutes:
        return max(1, int(float(args.max_runtime_minutes) * 60))
    runtime = config.get("runtime", {}) if isinstance(config.get("runtime", {}), dict) else {}
    minutes = runtime.get("max_runtime_minutes")
    return max(1, int(float(minutes) * 60)) if minutes else None


def _child_watchdog(config: dict[str, Any]) -> dict[str, int | None]:
    watchdog = config.get("child_watchdog", {}) if isinstance(config.get("child_watchdog", {}), dict) else {}
    if watchdog.get("enabled", True) is False:
        return {"heartbeat_stale_seconds": None, "kill_after_stale_seconds": None}
    return {
        "heartbeat_stale_seconds": int(watchdog.get("heartbeat_stale_seconds", 90)),
        "kill_after_stale_seconds": int(watchdog.get("kill_after_stale_seconds", 240)),
    }


def _stale_fallback_enabled(args: argparse.Namespace, config: dict[str, Any]) -> bool:
    fallback = config.get("fallback_email", {}) if isinstance(config.get("fallback_email", {}), dict) else {}
    return bool(args.use_latest_on_scanner_failure or args.send_stale_report_on_failure or fallback.get("enabled", False))


def _maybe_send_stale_digest(
    config: dict[str, Any],
    args: argparse.Namespace,
    started_at: str,
    reason: str,
    digest_enabled: bool,
    directional_signals_requested: bool,
) -> dict[str, Any]:
    if args.skip_email or getattr(args, "no_failure_email", False) or not config["email"].get("enabled", True):
        return {"attempted": False}
    digest_result = build_email_digest(
        config,
        digest_config_path=args.digest_config,
        preview=True,
        directional_signals_enabled=directional_signals_requested,
        include_directional_signals=args.include_directional_signals_in_email,
        core_watchlist_enabled=bool(getattr(args, "core_watchlist", False)),
        sp500_top5_enabled=bool(getattr(args, "sp500", False) or getattr(args, "sp500_top5", False)),
        sp500_nightly_enabled=bool(getattr(args, "nightly_sp500", False)),
        sp500_top_n=int(getattr(args, "sp500_top_n", 5) or 5),
        sp500_top_movers=int(getattr(args, 'sp500_mover_count', None) or getattr(args, 'mover_count', None) or getattr(args, 'sp500_top_movers', None) or 5),
        sp500_top_picks=int(getattr(args, "sp500_top_picks", None) or getattr(args, "sp500_top_n", 5) or 5),
        emerging_leaders_enabled=_emerging_enabled(args, bool(getattr(args, "nightly_sp500", False))),
        emerging_top_n=int(getattr(args, "emerging_top_n", None) or 5),
        sp500_ready_count=int(getattr(args, 'sp500_setup_count', None) or getattr(args, 'sp500_ready_count', None) or getattr(args, 'sp500_top_picks', None) or getattr(args, 'sp500_top_n', 5) or 5),
        emerging_ready_count=int(getattr(args, 'emerging_count', None) or getattr(args, 'emerging_ready_count', None) or getattr(args, 'emerging_top_n', None) or 5),
        require_ready_counts=_require_ready_counts(args, bool(getattr(args, "nightly_sp500", False))),
        allow_partial_ready_email=bool(getattr(args, 'allow_partial_ready_email', False) or getattr(args, 'allow_partial_email', False)),
        email_verbosity=_email_verbosity(args),
        include_not_ready_full_cards=bool(getattr(args, "include_not_ready_full_cards", False)),
        interactive_report=True,
    )
    if not digest_result or not digest_result.success:
        return {"attempted": True, "email_result": {"success": False, "sent": False, "dry_run": bool(args.dry_run), "error_message": "latest digest fallback unavailable"}, "digest_info": digest_log_fields(digest_result, enabled=digest_enabled)}
    warning_text = (
        "Fresh run issue\n\n"
        "- Scanner did not complete.\n"
        f"- Reason: {reason}\n"
        "- This email uses the latest available Qavorel report.\n"
        "- This report is STALE and NON-ACTIONABLE. Do not generate order tickets from it.\n"
        "- Review provider runtime logs before relying on freshness.\n\n"
    )
    html_warning = (
        "<div style=\"border:1px solid #f59e0b;background:#fffbeb;border-radius:12px;padding:14px;margin:0 0 18px;color:#92400e;\">"
        "<strong>Fresh run issue</strong>"
        "<ul><li>Scanner did not complete.</li>"
        f"<li>Reason: {reason}</li>"
        "<li>This email uses the latest available Qavorel report.</li>"
        "<li>This report is STALE and NON-ACTIONABLE. Do not generate order tickets from it.</li>"
        "<li>Review provider runtime logs before relying on freshness.</li></ul></div>"
    )
    subject = f"{MARKET_BRIEF_NAME} - STALE REPORT - {started_at[:10]}"
    html_body = None if args.plain_text_email else html_warning + digest_result.html
    email_result = Emailer(config).send_email(subject, warning_text + digest_result.text, dry_run=args.dry_run, html_body=html_body, plain_text=warning_text + digest_result.text)
    digest_info = digest_log_fields(
        digest_result,
        enabled=digest_enabled,
        html_sent=bool(html_body and email_result.get("success")),
        plain_text_fallback=bool(digest_result.text),
    )
    digest_info["stale_report_email_sent"] = bool(email_result.get("success"))
    digest_info["latest_report_reused"] = True
    digest_info["stale_report"] = True
    digest_info["actionable"] = False
    digest_info["actionability"] = "non_actionable"
    digest_info["order_tickets_allowed"] = False
    from projects.alphahunter.trading.stale_report_gate import mark_digest_artifacts_stale, stale_digest_warning_text

    digest_dir = resolve_path(config.get("automation_output_dir") or "projects/alphahunter/output/automation") / "digests"
    mark_digest_artifacts_stale(digest_dir, reason=reason)
    digest_info["stale_warning"] = stale_digest_warning_text()
    return {"attempted": True, "email_result": email_result, "digest_info": digest_info}


def _local_output_log_fields(provider_mode: str, *, scanner_invoked: bool) -> dict[str, Any]:
    return {
        "provider_mode": provider_mode,
        "scanner_invoked": scanner_invoked,
        "provider_calls_allowed": False,
        "provider_calls_made": 0,
        "fmp_calls_made": 0,
        "cache_only_mode": True,
    }


def _provider_runtime_log_fields(config: dict[str, Any], provider_mode: str, *, started_at: str | None = None) -> dict[str, Any]:
    budget_path = resolve_path(config["nightly_output_dir"]) / "provider_logs" / "fmp_budget_usage.json"
    budget = _read_json_file(budget_path) if _file_is_current_run_artifact(budget_path, started_at) else {}
    requests_attempted = int(budget.get("requests_attempted", 0) or 0) if isinstance(budget, dict) else 0
    return {
        "provider_mode": provider_mode,
        "provider_calls_allowed": provider_mode not in {"cache-only", "local-outputs-only"},
        "provider_calls_made": requests_attempted,
        "fmp_calls_made": requests_attempted,
        "fmp_calls_succeeded": int(budget.get("requests_succeeded", 0) or 0) if isinstance(budget, dict) else 0,
        "fmp_calls_failed": int(budget.get("requests_failed", 0) or 0) if isinstance(budget, dict) else 0,
        "fmp_calls_skipped_due_to_budget": int(budget.get("requests_skipped_due_to_budget", 0) or 0) if isinstance(budget, dict) else 0,
        "fmp_circuit_breaker_open": bool(budget.get("circuit_breaker_open", False)) if isinstance(budget, dict) else False,
        "fmp_calls_avoided_due_to_local_mode": False,
        "cache_only_mode": provider_mode == "cache-only",
    }


def _file_is_current_run_artifact(path: Path, started_at: str | None) -> bool:
    if not path.exists():
        return False
    if not started_at:
        return True
    try:
        started = datetime.fromisoformat(started_at.replace("Z", "+00:00")).timestamp()
    except Exception:
        return True
    return path.stat().st_mtime >= started - 1


def _read_json_file(path: Path) -> dict[str, Any]:
    try:
        if path.exists():
            payload = json.loads(path.read_text(encoding="utf-8"))
            return payload if isinstance(payload, dict) else {}
    except Exception:
        return {}
    return {}


def _write_running_log(
    config: dict[str, Any],
    started_at: str,
    calendar: dict[str, Any],
    report_paths: dict[str, Path],
    provider_mode: str,
    run_id: str,
    stage: str,
) -> None:
    payload = AutomationLog(
        automation_name=config["automation_name"],
        started_at=started_at,
        finished_at="",
        timezone=config["timezone"],
        date=calendar["date"],
        is_trading_day=calendar["is_trading_day"],
        skip_reason=calendar.get("skip_reason"),
        scanner_command=config["scanner_command"],
        scanner_success=False,
        scanner_exit_code=None,
        scanner_duration_seconds=None,
        report_paths={key: str(path) for key, path in report_paths.items()},
        email_enabled=bool(config["email"].get("enabled", True)),
        email_dry_run=bool(config["email"].get("dry_run", False)),
        email_sent=False,
        email_error=None,
        status="running",
        warnings=[],
        errors=[],
    ).to_dict()
    payload.update({
        "run_id": run_id,
        "provider_mode": provider_mode,
        "current_stage": stage,
        "heartbeat_at": started_at,
        "pid": os.getpid(),
        "scanner_invoked": False,
    })
    write_automation_log(config, payload)


def _write_automation_heartbeat(
    path: Path,
    started_at: str,
    run_id: str,
    stage: str,
    provider_mode: str,
    *,
    scanner_invoked: bool | None = None,
) -> None:
    payload = {
        "run_id": run_id,
        "status": "running",
        "started_at": started_at,
        "heartbeat_at": _utc_now(),
        "current_stage": stage,
        "provider_mode": provider_mode,
        "pid": os.getpid(),
    }
    if scanner_invoked is not None:
        payload["scanner_invoked"] = scanner_invoked
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _mark_scanner_heartbeat_failed(config: dict[str, Any], finished_at: str, errors: list[str]) -> None:
    path = resolve_path(config["nightly_output_dir"]) / "scanner_heartbeat.json"
    payload: dict[str, Any] = {}
    try:
        if path.exists():
            payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        payload = {}
    payload.update({
        "status": "failed",
        "current_stage": "failed",
        "heartbeat_at": finished_at,
        "finished_at": finished_at,
        "errors": errors,
    })
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _mark_scanner_heartbeat_not_invoked(config: dict[str, Any], finished_at: str, provider_mode: str) -> None:
    path = resolve_path(config["nightly_output_dir"]) / "scanner_heartbeat.json"
    payload = {
        "status": "not_invoked",
        "current_stage": "local_outputs_only",
        "provider_mode": provider_mode,
        "heartbeat_at": finished_at,
        "finished_at": finished_at,
        "scanner_invoked": False,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
