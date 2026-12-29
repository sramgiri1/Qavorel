"""CLI entry point for Qavorel nightly runs."""

from __future__ import annotations

import os
import sys

if __package__ in (None, ""):
    script_dir = os.path.dirname(os.path.abspath(__file__))
    if sys.path and os.path.abspath(sys.path[0]) == script_dir:
        sys.path.pop(0)
    repo_root = os.path.dirname(os.path.dirname(os.path.dirname(script_dir)))
    sys.path.insert(0, repo_root)
    from projects.alphahunter.nightly.alerts.alert_config import alerts_enabled, load_alert_config
    from projects.alphahunter.nightly.alerts.alert_integration import run_alerts, write_alert_error
    from projects.alphahunter.nightly.lightweight_backtest.backtest_config import backtest_enabled, load_backtest_config
    from projects.alphahunter.nightly.lightweight_backtest.backtest_integration import run_lightweight_backtest, write_backtest_error
    from projects.alphahunter.nightly.calibration.calibration_config import calibration_enabled, load_calibration_config
    from projects.alphahunter.nightly.calibration.calibration_report import run_calibration, write_calibration_error
    from projects.alphahunter.nightly.config import DEFAULT_CONFIG_PATH, load_config
    from projects.alphahunter.nightly.core_watchlist.core_watchlist_analyzer import apply_core_watchlist_universe
    from projects.alphahunter.nightly.core_watchlist.core_watchlist_config import load_core_watchlist_config
    from projects.alphahunter.nightly.core_watchlist.core_watchlist_integration import run_core_watchlist, run_sp500_constituent_refresh, run_sp500_nightly_outputs, run_sp500_top5
    from projects.alphahunter.nightly.directional_signals.signal_config import directional_signals_enabled, load_signal_config
    from projects.alphahunter.nightly.directional_signals.signal_integration import run_directional_signals, write_signal_error
    from projects.alphahunter.nightly.emerging_leaders.emerging_integration import run_emerging_leaders
    from projects.alphahunter.nightly.freshness.freshness_config import freshness_enabled, load_freshness_config
    from projects.alphahunter.nightly.freshness.freshness_integration import run_freshness_check, write_freshness_error
    from projects.alphahunter.nightly.news.news_config import load_news_config, news_enabled
    from projects.alphahunter.nightly.news.news_integration import run_news, write_news_error
    from projects.alphahunter.nightly.outcomes.outcome_config import load_outcome_config, outcome_enabled
    from projects.alphahunter.nightly.outcomes.outcome_integration import run_outcome_tracking, write_outcome_error
    from projects.alphahunter.nightly.providers.fmp_stable_probe import run_fmp_stable_probe
    from projects.alphahunter.nightly.research_plans.research_plan_config import load_research_plan_config, research_plans_enabled
    from projects.alphahunter.nightly.research_plans.research_plan_integration import run_research_plans, write_research_plan_error
    from projects.alphahunter.nightly.scanner import NightlyScanner
    from projects.alphahunter.nightly.sector_watchlists.sector_watchlist_config import load_sector_watchlist_config, sector_watchlists_enabled
    from projects.alphahunter.nightly.sector_watchlists.sector_watchlist_integration import run_sector_watchlists, write_sector_watchlist_error
    from projects.alphahunter.nightly.technical_indicators.technical_config import load_technical_config, technical_indicators_enabled
    from projects.alphahunter.nightly.technical_indicators.technical_integration import run_technical_indicators, write_technical_error
    from projects.alphahunter.nightly.technical_performance.technical_performance_config import load_technical_performance_config, technical_performance_enabled
    from projects.alphahunter.nightly.technical_performance.technical_performance_integration import run_technical_performance, write_technical_performance_error
    from projects.alphahunter.nightly.triage.triage_config import load_triage_config, triage_enabled
    from projects.alphahunter.nightly.triage.triage_integration import run_triage, write_triage_error
    from projects.alphahunter.nightly.universe.universe_integration import apply_m9_universe_to_scanner_config, run_universe_build, update_run_log as update_universe_run_log, write_universe_error
else:
    from .alerts.alert_config import alerts_enabled, load_alert_config
    from .alerts.alert_integration import run_alerts, write_alert_error
    from .lightweight_backtest.backtest_config import backtest_enabled, load_backtest_config
    from .lightweight_backtest.backtest_integration import run_lightweight_backtest, write_backtest_error
    from .calibration.calibration_config import calibration_enabled, load_calibration_config
    from .calibration.calibration_report import run_calibration, write_calibration_error
    from .config import DEFAULT_CONFIG_PATH, load_config
    from .core_watchlist.core_watchlist_analyzer import apply_core_watchlist_universe
    from .core_watchlist.core_watchlist_config import load_core_watchlist_config
    from .core_watchlist.core_watchlist_integration import run_core_watchlist, run_sp500_constituent_refresh, run_sp500_nightly_outputs, run_sp500_top5
    from .directional_signals.signal_config import directional_signals_enabled, load_signal_config
    from .directional_signals.signal_integration import run_directional_signals, write_signal_error
    from .emerging_leaders.emerging_integration import run_emerging_leaders
    from .freshness.freshness_config import freshness_enabled, load_freshness_config
    from .freshness.freshness_integration import run_freshness_check, write_freshness_error
    from .news.news_config import load_news_config, news_enabled
    from .news.news_integration import run_news, write_news_error
    from .outcomes.outcome_config import load_outcome_config, outcome_enabled
    from .outcomes.outcome_integration import run_outcome_tracking, write_outcome_error
    from .providers.fmp_stable_probe import run_fmp_stable_probe
    from .research_plans.research_plan_config import load_research_plan_config, research_plans_enabled
    from .research_plans.research_plan_integration import run_research_plans, write_research_plan_error
    from .scanner import NightlyScanner
    from .sector_watchlists.sector_watchlist_config import load_sector_watchlist_config, sector_watchlists_enabled
    from .sector_watchlists.sector_watchlist_integration import run_sector_watchlists, write_sector_watchlist_error
    from .technical_indicators.technical_config import load_technical_config, technical_indicators_enabled
    from .technical_indicators.technical_integration import run_technical_indicators, write_technical_error
    from .technical_performance.technical_performance_config import load_technical_performance_config, technical_performance_enabled
    from .technical_performance.technical_performance_integration import run_technical_performance, write_technical_performance_error
    from .triage.triage_config import load_triage_config, triage_enabled
    from .triage.triage_integration import run_triage, write_triage_error
    from .universe.universe_integration import apply_m9_universe_to_scanner_config, run_universe_build, update_run_log as update_universe_run_log, write_universe_error

import argparse
import json
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from projects.alphahunter.branding.brand import PRODUCT_BRAND


def main(argv: list[str] | None = None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    parser = argparse.ArgumentParser(description=f"Run {PRODUCT_BRAND} nightly analysis.")
    parser.add_argument("config", nargs="?", default=str(DEFAULT_CONFIG_PATH))
    parser.add_argument("--provider-config")
    parser.add_argument("--no-cache", action="store_true")
    parser.add_argument("--refresh-cache", action="store_true")
    parser.add_argument("--provider", choices=["yfinance", "fmp", "finnhub", "polygon"])
    parser.add_argument("--provider-validation-only", action="store_true")
    parser.add_argument("--live-provider-smoke", action="store_true")
    parser.add_argument("--provider-mode", choices=["live", "cache-first", "cache-only", "local-outputs-only", "yfinance-only", "fmp-live"])
    parser.add_argument("--provider-timeout-seconds", type=int)
    parser.add_argument("--max-fmp-calls", type=int)
    parser.add_argument("--progress", action="store_true")
    parser.add_argument("--verbose-provider", action="store_true")
    parser.add_argument("--fmp-stable-probe", action="store_true")
    parser.add_argument("--symbol", default="AAPL")
    parser.add_argument("--allow-unstable-fmp", action="store_true")
    parser.add_argument("--brain-config")
    parser.add_argument("--disable-brain-v2", action="store_true")
    parser.add_argument("--no-history", action="store_true")
    parser.add_argument("--reset-state", action="store_true")
    parser.add_argument("--calibration-config")
    parser.add_argument("--disable-calibration", action="store_true")
    parser.add_argument("--outcome-config")
    parser.add_argument("--disable-outcomes", action="store_true")
    parser.add_argument("--reset-outcome-store", action="store_true")
    parser.add_argument("--triage-config")
    parser.add_argument("--disable-triage", action="store_true")
    parser.add_argument("--reset-triage-memory", action="store_true")
    parser.add_argument("--alert-config")
    parser.add_argument("--disable-alerts", action="store_true")
    parser.add_argument("--reset-alert-history", action="store_true")
    parser.add_argument("--lightweight-backtest-config")
    parser.add_argument("--disable-lightweight-backtest", action="store_true")
    parser.add_argument("--backtest-only", action="store_true")
    parser.add_argument("--news-config")
    parser.add_argument("--disable-news", action="store_true")
    parser.add_argument("--news-only", action="store_true")
    parser.add_argument("--refresh-news-cache", action="store_true")
    parser.add_argument("--directional-signals", action="store_true")
    parser.add_argument("--disable-directional-signals", action="store_true")
    parser.add_argument("--directional-signal-config")
    parser.add_argument("--signals-only", action="store_true")
    parser.add_argument("--freshness-config")
    parser.add_argument("--disable-freshness", action="store_true")
    parser.add_argument("--sector-watchlist-config")
    parser.add_argument("--disable-sector-watchlists", action="store_true")
    parser.add_argument("--technical-indicators", action="store_true")
    parser.add_argument("--disable-technical-indicators", action="store_true")
    parser.add_argument("--technical-only", action="store_true")
    parser.add_argument("--technical-config")
    parser.add_argument("--technical-performance", action="store_true")
    parser.add_argument("--disable-technical-performance", action="store_true")
    parser.add_argument("--technical-performance-only", action="store_true")
    parser.add_argument("--technical-performance-config")
    parser.add_argument("--research-plans", action="store_true")
    parser.add_argument("--disable-research-plans", action="store_true")
    parser.add_argument("--research-plans-only", action="store_true")
    parser.add_argument("--research-plan-config")
    parser.add_argument("--core-watchlist", action="store_true")
    parser.add_argument("--core-watchlist-only", action="store_true")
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
    parser.add_argument("--legacy-markdown-reports", action="store_true")
    parser.add_argument("--html-reports-only", action="store_true")
    parser.add_argument("--smart-nightly-config")
    parser.add_argument("--core-watchlist-full", action="store_true")
    parser.add_argument("--rebuild-core-watchlist", action="store_true")
    parser.add_argument("--refresh-sp500-constituents", action="store_true")
    parser.add_argument("--core-watchlist-config")
    parser.add_argument("--core-watchlist-size", type=int)
    parser.add_argument("--disable-core-watchlist", action="store_true")
    parser.add_argument("--build-universe", action="store_true")
    parser.add_argument("--universe-config")
    parser.add_argument("--skip-universe-build", action="store_true")
    parser.add_argument("--use-m9-universe", action="store_true")
    parser.add_argument("--disable-m9-universe", action="store_true")
    args = parser.parse_args(argv)
    config_path = args.config
    config = load_config(config_path)
    nightly_sp500_enabled = _apply_nightly_sp500_defaults(args, config)
    if getattr(args, "watchlist", None):
        config["watchlist"] = args.watchlist
        config["_watchlist"] = args.watchlist
    if getattr(args, "watchlist_file", None):
        config["watchlist_file"] = args.watchlist_file
        config["_watchlist_file"] = args.watchlist_file
    if args.provider_config:
        config["provider_config_file"] = args.provider_config
    if args.provider_mode:
        config["provider_mode"] = args.provider_mode
    if args.fmp_stable_probe:
        result = run_fmp_stable_probe(
            args.provider_config or config.get("provider_config_file"),
            symbol=args.symbol,
            max_fmp_calls=args.max_fmp_calls or 1,
            request_timeout_seconds=args.provider_timeout_seconds,
        )
        print(f"FMP stable probe status: {'passed' if result.get('fmp_live_request_succeeded') else 'failed'}")
        print(f"FMP endpoint family: {result.get('fmp_endpoint_family')}")
        print(f"FMP requests attempted: {result.get('fmp_requests_attempted')}")
        print(f"FMP HTTP status: {result.get('last_fmp_http_status')}")
        print("FMP stable probe JSON: projects/alphahunter/output/nightly/provider_logs/fmp_stable_probe.json")
        print("FMP stable probe Markdown: projects/alphahunter/output/nightly/provider_logs/fmp_stable_probe.md")
        if result.get("error_type"):
            print(f"FMP error type: {result.get('error_type')}", file=sys.stderr)
        return 0 if result.get("fmp_live_request_succeeded") else 1
    if args.brain_config:
        config["brain_config_file"] = args.brain_config
    if args.disable_brain_v2:
        config["use_brain_v2"] = False
    if args.no_history:
        config["write_history"] = False
    if args.calibration_config:
        config["calibration_config_file"] = args.calibration_config
    if args.disable_calibration:
        config["use_calibration"] = False
    if args.outcome_config:
        config["outcome_config_file"] = args.outcome_config
    if args.disable_outcomes:
        config["use_outcome_tracking"] = False
    if args.triage_config:
        config["triage_config_file"] = args.triage_config
    if args.disable_triage:
        config["use_watchlist_triage"] = False
    if args.alert_config:
        config["alert_config_file"] = args.alert_config
    if args.disable_alerts:
        config["use_smart_alerts"] = False
    if args.lightweight_backtest_config:
        config["lightweight_backtest_config_file"] = args.lightweight_backtest_config
    if args.disable_lightweight_backtest:
        config["use_lightweight_backtest"] = False
    if args.news_config:
        config["news_config_file"] = args.news_config
    if args.disable_news:
        config["use_news_catalyst_lite"] = False
    if args.directional_signal_config:
        config["directional_signal_config_file"] = args.directional_signal_config
    if args.freshness_config:
        config["freshness_config_file"] = args.freshness_config
    if args.disable_freshness:
        config["use_freshness_checks"] = False
    if args.sector_watchlist_config:
        config["sector_watchlist_config_file"] = args.sector_watchlist_config
    if args.disable_sector_watchlists:
        config["use_sector_watchlists"] = False
    if args.technical_config:
        config["technical_indicator_config_file"] = args.technical_config
    if args.technical_indicators:
        config["use_technical_indicators"] = True
    if args.disable_technical_indicators:
        config["use_technical_indicators"] = False
    if args.technical_performance_config:
        config["technical_performance_config_file"] = args.technical_performance_config
    if args.technical_performance:
        config["use_technical_performance_tracking"] = True
    if args.disable_technical_performance:
        config["use_technical_performance_tracking"] = False
    if args.research_plan_config:
        config["research_plan_config_file"] = args.research_plan_config
    if args.research_plans:
        config["use_research_plans"] = True
    if args.disable_research_plans:
        config["use_research_plans"] = False
    if args.core_watchlist_config:
        config["core_watchlist_config_file"] = args.core_watchlist_config
    if args.core_watchlist:
        config["use_core_watchlist"] = True
    if args.sp500 or args.sp500_top5:
        config["use_core_watchlist"] = True
    if args.disable_core_watchlist:
        config["use_core_watchlist"] = False
    if args.directional_signals:
        config["use_directional_signals"] = True
    if args.disable_directional_signals:
        config["use_directional_signals"] = False
    if args.universe_config:
        config["universe_config_file"] = args.universe_config
    if args.use_m9_universe:
        config["use_m9_universe"] = True
    if args.disable_m9_universe:
        config["use_m9_universe"] = False
    if args.provider_validation_only:
        return _run_provider_validation_only(args, config)
    if args.live_provider_smoke:
        return _run_live_provider_smoke(args, config)
    if args.backtest_only:
        return _run_backtest_only(args, config)
    if args.news_only:
        return _run_news_only(args, config)
    if args.signals_only:
        return _run_signals_only(args, config)
    if args.technical_only:
        return _run_technical_only(args, config)
    if args.technical_performance_only:
        return _run_technical_performance_only(args, config)
    if args.research_plans_only:
        return _run_research_plans_only(args, config)
    if args.emerging_leaders_only:
        return _run_emerging_leaders_only(args, config)
    if args.refresh_sp500_constituents:
        return _run_sp500_constituents_refresh(args, config)
    if nightly_sp500_enabled and not args.sp500_full:
        return _run_sp500_nightly_only(args, config)
    if (args.sp500 or args.sp500_top5) and not args.sp500_full:
        return _run_sp500_top5_only(args, config)
    if args.core_watchlist_only or args.rebuild_core_watchlist:
        return _run_core_watchlist_only(args, config)
    _apply_fmp_stable_probe_guard(args, config)
    universe_result = None
    universe_error = None
    if args.build_universe and not args.skip_universe_build:
        try:
            universe_result = run_universe_build(args.universe_config or config.get("universe_config_file"))
        except Exception as exc:
            universe_error = exc
            error_path = write_universe_error(args.universe_config or config.get("universe_config_file"), exc)
            if not config.get("fallback_universe_file"):
                print(f"Universe build failed: {exc}", file=sys.stderr)
                return 1
            config.setdefault("_pre_scanner_output_paths", {})["universe_error"] = str(error_path)
    config, selected_universe = apply_m9_universe_to_scanner_config(
        config,
        args.universe_config or config.get("universe_config_file"),
        force_use=args.use_m9_universe,
        disabled=args.disable_m9_universe,
    )
    if (args.core_watchlist or args.sp500_full or args.core_watchlist_full) and not args.disable_core_watchlist:
        config, core_universe = apply_core_watchlist_universe(
            config,
            args.core_watchlist_config or config.get("core_watchlist_config_file"),
            rebuild=args.rebuild_core_watchlist,
            target_count=args.core_watchlist_size,
        )
        selected_universe = core_universe or selected_universe
    try:
        result = NightlyScanner(
            config,
            provider_config_path=args.provider_config,
            forced_provider=args.provider,
            no_cache=args.no_cache,
            refresh_cache=args.refresh_cache,
            brain_config_path=args.brain_config,
            disable_brain_v2=args.disable_brain_v2,
            no_history=args.no_history,
            reset_state_requested=args.reset_state,
            provider_mode=args.provider_mode,
            provider_timeout_seconds=args.provider_timeout_seconds,
            max_fmp_calls=args.max_fmp_calls,
            progress=args.progress,
            verbose_provider=args.verbose_provider,
        ).run()
    except Exception as exc:
        print(f"Scanner failed: {exc}", file=sys.stderr)
        return 1
    downstream_ready = bool(result.output_paths or result.top_25 or result.all_scored_candidates)
    if universe_result:
        result.output_paths.update(universe_result.get("output_paths", {}))
        update_universe_run_log(universe_result.get("config", {}) if isinstance(universe_result.get("config"), dict) else {"input_files": {"run_log_json": result.output_paths.get("run_log_json", "projects/alphahunter/output/nightly/run_log.json")}}, "success", universe_result.get("output_paths", {}), None, universe_result.get("summary", {}))
        print(f"Universe build eligible symbols: {universe_result.get('summary', {}).get('eligible_count', 0)}")
    if universe_error:
        print(f"Universe build failed without stopping scanner: {universe_error}", file=sys.stderr)
    if selected_universe:
        print(f"Universe file: {selected_universe}")
    calibration_result = None
    calibration_error = None
    if not args.disable_calibration and downstream_ready:
        _write_run_heartbeat(config, "calibration")
        try:
            calibration_config = load_calibration_config(args.calibration_config or config.get("calibration_config_file"))
            if calibration_enabled(config, calibration_config):
                calibration_result = run_calibration(args.calibration_config or config.get("calibration_config_file"))
                result.output_paths.update(calibration_result.output_paths)
        except Exception as exc:  # Calibration cannot fail the scanner run.
            calibration_error = exc
            error_path = write_calibration_error(args.calibration_config or config.get("calibration_config_file"), exc)
            result.output_paths["calibration_error"] = str(error_path)
    print(f"Scanner: {config['scanner_name']}")
    print(f"Timestamp: {result.generated_at}")
    print(f"Tickers loaded: {result.tickers_loaded}")
    print(f"Tickers scanned: {result.tickers_scanned}")
    print(f"Passed filters: {result.passed_filters}")
    print(f"Failed filters: {result.failed_filters}")
    if result.brain_v2_summary:
        print(f"Brain v2 candidates scored: {result.brain_v2_summary.get('candidates_scored', 0)}")
        print(f"Brain v2 Top 25: {result.brain_v2_summary.get('top_25_count', 0)}")
    if calibration_result:
        print(f"Calibration grade: {calibration_result.quality_review.get('quality_grade')}")
    if calibration_error:
        print(f"Calibration failed without stopping scanner: {calibration_error}", file=sys.stderr)
    outcome_result = None
    outcome_error = None
    if not args.disable_outcomes and downstream_ready:
        try:
            with _stage_heartbeat(config, "outcome_tracking"):
                outcome_config = load_outcome_config(args.outcome_config or config.get("outcome_config_file"))
                if outcome_enabled(config, outcome_config):
                    outcome_result = run_outcome_tracking(args.outcome_config or config.get("outcome_config_file"), reset_store=args.reset_outcome_store)
                    result.output_paths.update(outcome_result.get("output_paths", {}))
        except Exception as exc:  # Outcome tracking cannot fail the scanner run.
            outcome_error = exc
            error_path = write_outcome_error(args.outcome_config or config.get("outcome_config_file"), exc)
            result.output_paths["outcome_error"] = str(error_path)
    if outcome_result:
        summary = outcome_result.get("summary", {})
        print(f"Outcome tracked candidates: {summary.get('tracked_candidate_count', 0)}")
        print(f"Outcome new selections: {summary.get('new_selections_today', 0)}")
    if outcome_error:
        print(f"Outcome tracking failed without stopping scanner: {outcome_error}", file=sys.stderr)
    news_result = None
    news_error = None
    if not args.disable_news and downstream_ready:
        _write_run_heartbeat(config, "news_catalysts")
        try:
            news_config = load_news_config(args.news_config or config.get("news_config_file"))
            if news_enabled(config, news_config):
                news_result = run_news(args.news_config or config.get("news_config_file"), refresh_cache=args.refresh_news_cache)
                result.output_paths.update(news_result.get("output_paths", {}))
        except Exception as exc:  # News/catalyst lite cannot fail the scanner run.
            news_error = exc
            error_path = write_news_error(args.news_config or config.get("news_config_file"), exc)
            result.output_paths["news_error"] = str(error_path)
    if news_result:
        summary = news_result.get("summary", {})
        print(f"News catalysts: {summary.get('catalyst_count', 0)} across {summary.get('tickers_with_news', 0)} tickers with news")
    if news_error:
        print(f"News/catalyst lite failed without stopping scanner: {news_error}", file=sys.stderr)
    triage_result = None
    triage_error = None
    if not args.disable_triage and downstream_ready:
        _write_run_heartbeat(config, "triage")
        try:
            triage_config = load_triage_config(args.triage_config or config.get("triage_config_file"))
            if triage_enabled(config, triage_config):
                triage_result = run_triage(args.triage_config or config.get("triage_config_file"), reset_memory_requested=args.reset_triage_memory)
                result.output_paths.update(triage_result.get("output_paths", {}))
        except Exception as exc:  # Triage cannot fail the scanner run.
            triage_error = exc
            error_path = write_triage_error(args.triage_config or config.get("triage_config_file"), exc)
            result.output_paths["triage_error"] = str(error_path)
    if triage_result:
        summary = triage_result.get("summary", {})
        print(f"Triage review queue: {summary.get('review_queue_count', 0)}")
        print(f"Triage buckets with candidates: {sum(1 for count in summary.get('bucket_counts', {}).values() if count)}")
    if triage_error:
        print(f"Triage failed without stopping scanner: {triage_error}", file=sys.stderr)
    alert_result = None
    alert_error = None
    if not args.disable_alerts and downstream_ready:
        _write_run_heartbeat(config, "alerts")
        try:
            alert_config = load_alert_config(args.alert_config or config.get("alert_config_file"))
            if alerts_enabled(config, alert_config):
                alert_result = run_alerts(args.alert_config or config.get("alert_config_file"), reset_history_requested=args.reset_alert_history)
                result.output_paths.update(alert_result.get("output_paths", {}))
        except Exception as exc:  # Alerts cannot fail the scanner run.
            alert_error = exc
            error_path = write_alert_error(args.alert_config or config.get("alert_config_file"), exc)
            result.output_paths["alert_error"] = str(error_path)
    if alert_result:
        summary = alert_result.get("summary", {})
        print(f"Smart alerts: {summary.get('unsuppressed_alerts', 0)} active, {summary.get('suppressed_alerts', 0)} suppressed")
    if alert_error:
        print(f"Alerts failed without stopping scanner: {alert_error}", file=sys.stderr)
    backtest_result = None
    backtest_error = None
    if not args.disable_lightweight_backtest and downstream_ready:
        _write_run_heartbeat(config, "backtest")
        try:
            backtest_config = load_backtest_config(args.lightweight_backtest_config or config.get("lightweight_backtest_config_file"))
            if backtest_enabled(config, backtest_config):
                backtest_result = run_lightweight_backtest(args.lightweight_backtest_config or config.get("lightweight_backtest_config_file"))
                result.output_paths.update(backtest_result.get("output_paths", {}))
        except Exception as exc:  # Lightweight backtest cannot fail the scanner run.
            backtest_error = exc
            error_path = write_backtest_error(args.lightweight_backtest_config or config.get("lightweight_backtest_config_file"), exc)
            result.output_paths["backtest_error"] = str(error_path)
    if backtest_result:
        summary = backtest_result.get("summary", {})
        print(f"Lightweight backtest strategies: {summary.get('strategy_count', 0)}")
        print(f"Lightweight backtest completed windows: {summary.get('completed_candidate_windows', 0)}")
    if backtest_error:
        print(f"Lightweight backtest failed without stopping scanner: {backtest_error}", file=sys.stderr)
    signal_result = None
    signal_error = None
    if not args.disable_directional_signals and downstream_ready:
        _write_run_heartbeat(config, "building_directional_signals")
        try:
            signal_config = load_signal_config(args.directional_signal_config or config.get("directional_signal_config_file"))
            if directional_signals_enabled(config, signal_config, explicit_cli_opt_in=args.directional_signals, disabled=args.disable_directional_signals):
                signal_result = run_directional_signals(
                    args.directional_signal_config or config.get("directional_signal_config_file"),
                    nightly_config=config,
                    explicit_cli_opt_in=args.directional_signals,
                    disabled=args.disable_directional_signals,
                )
                result.output_paths.update(signal_result.get("output_paths", {}))
            else:
                print("Directional Signals: Disabled")
        except Exception as exc:  # Directional signals cannot fail the scanner run.
            signal_error = exc
            error_path = write_signal_error(args.directional_signal_config or config.get("directional_signal_config_file"), exc)
            result.output_paths["directional_signal_error"] = str(error_path)
    if signal_result:
        summary = signal_result.get("summary", {})
        print("Directional Signals: Enabled")
        print(f"Directional signal candidates: {summary.get('candidate_count', 0)}")
        print(f"Directional signal counts: {summary.get('signal_counts', {})}")
    if signal_error:
        print(f"Directional signals failed without stopping scanner: {signal_error}", file=sys.stderr)
    freshness_result = None
    freshness_error = None
    if not args.disable_freshness and downstream_ready:
        _write_run_heartbeat(config, "freshness")
        try:
            freshness_config = load_freshness_config(args.freshness_config or config.get("freshness_config_file"))
            if freshness_enabled(config, freshness_config):
                freshness_result = run_freshness_check(args.freshness_config or config.get("freshness_config_file"))
                result.output_paths.update(freshness_result.get("output_paths", {}))
        except Exception as exc:
            freshness_error = exc
            error_path = write_freshness_error(args.freshness_config or config.get("freshness_config_file"), exc)
            result.output_paths["freshness_error"] = str(error_path)
    if freshness_result:
        summary = freshness_result.get("summary", {})
        print(f"Data freshness: {summary.get('freshness_status', 'unknown')} ({summary.get('stale_candidate_count', 0)} stale candidates)")
    if freshness_error:
        print(f"Freshness check failed without stopping scanner: {freshness_error}", file=sys.stderr)
    sector_result = None
    sector_error = None
    if not args.disable_sector_watchlists and downstream_ready:
        _write_run_heartbeat(config, "sector_watchlists")
        try:
            sector_config = load_sector_watchlist_config(args.sector_watchlist_config or config.get("sector_watchlist_config_file"))
            if sector_watchlists_enabled(config, sector_config):
                sector_result = run_sector_watchlists(args.sector_watchlist_config or config.get("sector_watchlist_config_file"))
                result.output_paths.update(sector_result.get("output_paths", {}))
        except Exception as exc:
            sector_error = exc
            error_path = write_sector_watchlist_error(args.sector_watchlist_config or config.get("sector_watchlist_config_file"), exc)
            result.output_paths["sector_watchlist_error"] = str(error_path)
    if sector_result:
        summary = sector_result.get("summary", {})
        print(f"Sector watchlists: {summary.get('sector_count', 0)} active sectors, {summary.get('candidate_count', 0)} candidates")
    if sector_error:
        print(f"Sector watchlists failed without stopping scanner: {sector_error}", file=sys.stderr)
    technical_result = None
    technical_error = None
    if not args.disable_technical_indicators and downstream_ready:
        _write_run_heartbeat(config, "building_technical_indicators")
        try:
            technical_config = load_technical_config(args.technical_config or config.get("technical_indicator_config_file"))
            if technical_indicators_enabled(config, technical_config):
                technical_result = run_technical_indicators(args.technical_config or config.get("technical_indicator_config_file"))
                result.output_paths.update(technical_result.get("output_paths", {}))
        except Exception as exc:
            technical_error = exc
            error_path = write_technical_error(args.technical_config or config.get("technical_indicator_config_file"), exc)
            result.output_paths["technical_indicator_error"] = str(error_path)
    if technical_result:
        summary = technical_result.get("summary", {})
        print(f"Technical indicators: {summary.get('mode', 'shadow')} mode, {summary.get('candidates_processed', 0)} candidates processed")
        print(f"Technical provider calls made: {summary.get('provider_calls_made', 0)}")
    if technical_error:
        print(f"Technical indicators failed without stopping scanner: {technical_error}", file=sys.stderr)
    performance_result = None
    performance_error = None
    if not args.disable_technical_performance and downstream_ready:
        _write_run_heartbeat(config, "technical_performance")
        try:
            performance_config = load_technical_performance_config(args.technical_performance_config or config.get("technical_performance_config_file"))
            if technical_performance_enabled(config, performance_config):
                performance_result = run_technical_performance(args.technical_performance_config or config.get("technical_performance_config_file"))
                result.output_paths.update(performance_result.get("output_paths", {}))
        except Exception as exc:
            performance_error = exc
            error_path = write_technical_performance_error(args.technical_performance_config or config.get("technical_performance_config_file"), exc)
            result.output_paths["technical_performance_error"] = str(error_path)
    if performance_result:
        summary = performance_result.get("summary", {})
        print(f"Technical performance: {summary.get('events_total', 0)} events, {summary.get('completed_windows', 0)} completed windows")
        print(f"Technical performance provider calls made: {summary.get('provider_calls_made', 0)}")
    if performance_error:
        print(f"Technical performance failed without stopping scanner: {performance_error}", file=sys.stderr)
    research_plan_result = None
    research_plan_error = None
    if not args.disable_research_plans and downstream_ready:
        _write_run_heartbeat(config, "research_plans")
        try:
            research_config = load_research_plan_config(args.research_plan_config or config.get("research_plan_config_file"))
            if research_plans_enabled(config, research_config):
                research_plan_result = run_research_plans(args.research_plan_config or config.get("research_plan_config_file"))
                result.output_paths.update(research_plan_result.get("output_paths", {}))
        except Exception as exc:
            research_plan_error = exc
            error_path = write_research_plan_error(args.research_plan_config or config.get("research_plan_config_file"), exc)
            result.output_paths["research_plan_error"] = str(error_path)
    if research_plan_result:
        summary = research_plan_result.get("summary", {})
        print(f"Research plans: {summary.get('plans_generated', 0)} generated, {summary.get('plans_unavailable', 0)} unavailable")
        print(f"Research plan provider calls made: {summary.get('provider_calls_made', 0)}")
    if research_plan_error:
        print(f"Research plans failed without stopping scanner: {research_plan_error}", file=sys.stderr)
    print("Top 10 tickers:", ", ".join(item["ticker"] for item in result.top_25[:10]) or "none")
    _write_run_heartbeat(config, "completed", status="completed")
    print("Output paths:")
    for key, path in result.output_paths.items():
        print(f"- {key}: {path}")
    return 0


def _run_provider_validation_only(args: argparse.Namespace, config: dict) -> int:
    try:
        if __package__ in (None, ""):
            from projects.alphahunter.nightly.providers.provider_router import ProviderRouter
        else:
            from .providers.provider_router import ProviderRouter
        router = ProviderRouter(args.provider_config or config.get("provider_config_file"), forced_provider=args.provider, no_cache=args.no_cache, refresh_cache=args.refresh_cache)
        paths = router.write_provider_logs(config.get("output_dir", "projects/alphahunter/output/nightly"))
        print("Provider validation completed.")
        print(f"Providers available: {', '.join(router.providers_available) or 'none'}")
        for key, path in paths.items():
            print(f"- {key}: {path}")
        return 0
    except Exception as exc:
        print(f"Provider validation failed: {exc}", file=sys.stderr)
        return 1


def _run_backtest_only(args: argparse.Namespace, config: dict) -> int:
    try:
        result = run_lightweight_backtest(args.lightweight_backtest_config or config.get("lightweight_backtest_config_file"))
        summary = result.get("summary", {})
        print("Lightweight backtest completed.")
        print(f"Strategies evaluated: {summary.get('strategy_count', 0)}")
        print(f"Completed candidate windows: {summary.get('completed_candidate_windows', 0)}")
        for key, path in result.get("output_paths", {}).items():
            print(f"- {key}: {path}")
        return 0
    except Exception as exc:
        print(f"Lightweight backtest failed: {exc}", file=sys.stderr)
        return 1


def _run_news_only(args: argparse.Namespace, config: dict) -> int:
    try:
        result = run_news(args.news_config or config.get("news_config_file"), refresh_cache=args.refresh_news_cache)
        summary = result.get("summary", {})
        print("News and catalyst lite completed.")
        print(f"Tickers requested: {summary.get('tickers_requested', 0)}")
        print(f"Catalysts detected: {summary.get('catalyst_count', 0)}")
        print(f"Manual review items: {summary.get('manual_review_count', 0)}")
        for key, path in result.get("output_paths", {}).items():
            print(f"- {key}: {path}")
        return 0
    except Exception as exc:
        print(f"News and catalyst lite failed: {exc}", file=sys.stderr)
        return 1


def _run_signals_only(args: argparse.Namespace, config: dict) -> int:
    try:
        result = run_directional_signals(
            args.directional_signal_config or config.get("directional_signal_config_file"),
            nightly_config=config,
            explicit_cli_opt_in=args.directional_signals,
            disabled=args.disable_directional_signals,
            write_disabled=True,
        )
        summary = result.get("summary", {})
        print(f"Directional Signals: {'Enabled' if result.get('enabled') else 'Disabled'}")
        print(f"Candidates evaluated: {summary.get('candidate_count', 0)}")
        print(f"Signal counts: {summary.get('signal_counts', {})}")
        for key, path in result.get("output_paths", {}).items():
            print(f"- {key}: {path}")
        if not args.disable_freshness:
            freshness_result = run_freshness_check(args.freshness_config or config.get("freshness_config_file"))
            print(f"Data freshness: {freshness_result.get('summary', {}).get('freshness_status', 'unknown')}")
            for key, path in freshness_result.get("output_paths", {}).items():
                print(f"- {key}: {path}")
        if not args.disable_sector_watchlists:
            sector_result = run_sector_watchlists(args.sector_watchlist_config or config.get("sector_watchlist_config_file"))
            print(f"Sector watchlists: {sector_result.get('summary', {}).get('sector_count', 0)} active sectors")
            for key, path in sector_result.get("output_paths", {}).items():
                print(f"- {key}: {path}")
        return 0
    except Exception as exc:
        print(f"Directional signals failed: {exc}", file=sys.stderr)
        return 1


def _run_technical_only(args: argparse.Namespace, config: dict) -> int:
    try:
        result = run_technical_indicators(args.technical_config or config.get("technical_indicator_config_file"))
        summary = result.get("summary", {})
        print("Technical indicators completed.")
        print(f"Mode: {summary.get('mode', 'shadow')}")
        print(f"ta available: {summary.get('ta_available')}")
        print(f"Candidates processed: {summary.get('candidates_processed', 0)}")
        print(f"Insufficient history: {summary.get('insufficient_history_count', 0)}")
        print(f"Provider calls made: {summary.get('provider_calls_made', 0)}")
        for key, path in result.get("output_paths", {}).items():
            print(f"- {key}: {path}")
        return 0
    except Exception as exc:
        print(f"Technical indicators failed: {exc}", file=sys.stderr)
        return 1


def _run_technical_performance_only(args: argparse.Namespace, config: dict) -> int:
    try:
        result = run_technical_performance(args.technical_performance_config or config.get("technical_performance_config_file"))
        summary = result.get("summary", {})
        print("Technical performance tracking completed.")
        print(f"Mode: {summary.get('mode', 'local_outputs_only')}")
        print(f"Events tracked: {summary.get('events_total', 0)}")
        print(f"Events added this run: {summary.get('events_added_this_run', 0)}")
        print(f"Completed windows: {summary.get('completed_windows', 0)}")
        print(f"Pending windows: {summary.get('pending_windows', 0)}")
        print(f"Provider calls made: {summary.get('provider_calls_made', 0)}")
        for key, path in result.get("output_paths", {}).items():
            print(f"- {key}: {path}")
        return 0
    except Exception as exc:
        print(f"Technical performance tracking failed: {exc}", file=sys.stderr)
        return 1


def _run_research_plans_only(args: argparse.Namespace, config: dict) -> int:
    try:
        result = run_research_plans(args.research_plan_config or config.get("research_plan_config_file"))
        summary = result.get("summary", {})
        print("Research plans completed.")
        print(f"Mode: {summary.get('mode', 'local_outputs_only')}")
        print(f"Plans generated: {summary.get('plans_generated', 0)}")
        print(f"Plans unavailable: {summary.get('plans_unavailable', 0)}")
        print(f"Risk-only cards: {summary.get('risk_only_cards', 0)}")
        print(f"Provider calls made: {summary.get('provider_calls_made', 0)}")
        for key, path in result.get("output_paths", {}).items():
            print(f"- {key}: {path}")
        return 0
    except Exception as exc:
        print(f"Research plans failed: {exc}", file=sys.stderr)
        return 1


def _run_emerging_leaders_only(args: argparse.Namespace, config: dict) -> int:
    try:
        result = run_emerging_leaders(
            config.get("emerging_leaders_config_file"),
            top_n=int(getattr(args, "emerging_top_n", None) or 5),
            universe=getattr(args, "emerging_universe", None) or "market",
            watchlist=getattr(args, "watchlist", None) or config.get("watchlist"),
            watchlist_file=getattr(args, "watchlist_file", None) or config.get("watchlist_file"),
        )
        summary = result.get("summary", {})
        print("Emerging Leaders completed.")
        print(f"Candidates considered: {summary.get('emerging_candidates_considered', 0)}")
        print(f"Complete emerging leaders: {summary.get('emerging_complete_count', 0)}")
        print(f"Selected: {', '.join(summary.get('emerging_selected_tickers', [])) or 'none'}")
        print(f"Provider calls made: {summary.get('provider_calls_made', 0)}")
        for key, path in result.get("output_paths", {}).items():
            print(f"- {key}: {path}")
        return 0 if not summary.get("errors") else 1
    except Exception as exc:
        print(f"Emerging Leaders failed: {exc}", file=sys.stderr)
        return 1


def _apply_nightly_sp500_defaults(args: argparse.Namespace, config: dict) -> bool:
    if not bool(getattr(args, "nightly_sp500", False)):
        return False
    args.sp500 = True
    args.sp500_top5 = True
    args.sp500_top_movers = int(args.sp500_top_movers or 5)
    args.sp500_top_picks = int(args.sp500_top_picks or args.sp500_top_n or 5)
    args.sp500_top_n = int(args.sp500_top_picks)
    args.provider_mode = args.provider_mode or "cache-first"
    args.max_fmp_calls = args.max_fmp_calls if args.max_fmp_calls is not None else 25
    args.progress = True
    args.directional_signals = True
    args.technical_indicators = True
    args.research_plans = True
    args.emerging_leaders = not bool(getattr(args, "disable_emerging_leaders", False))
    args.emerging_top_n = int(getattr(args, "emerging_top_n", None) or 5)
    args.emerging_universe = getattr(args, "emerging_universe", None) or "market"
    args.html_reports_only = True
    config["provider_mode"] = args.provider_mode
    config["use_core_watchlist"] = True
    config["use_directional_signals"] = True
    config["use_technical_indicators"] = True
    config["use_research_plans"] = True
    config["_emerging_leaders_enabled"] = not bool(getattr(args, "disable_emerging_leaders", False))
    config["_emerging_top_n"] = int(args.emerging_top_n)
    config["_emerging_universe"] = args.emerging_universe
    config["_run_profile"] = "sp500-nightly"
    config["_smart_defaults_applied"] = True
    if getattr(args, "smart_nightly_config", None):
        config["smart_nightly_config_file"] = args.smart_nightly_config
    return True


def _run_sp500_nightly_only(args: argparse.Namespace, config: dict) -> int:
    try:
        result = run_sp500_nightly_outputs(
            args.core_watchlist_config or config.get("core_watchlist_config_file"),
            top_movers=int(args.sp500_top_movers or 5),
            top_picks=int(args.sp500_top_picks or args.sp500_top_n or 5),
            emerging_enabled=not bool(getattr(args, "disable_emerging_leaders", False)),
            emerging_top_n=int(getattr(args, "emerging_top_n", None) or 5),
            emerging_universe=getattr(args, "emerging_universe", None) or "market",
            emerging_config_path=config.get("emerging_leaders_config_file"),
            legacy_markdown_reports=bool(getattr(args, "legacy_markdown_reports", False)),
            watchlist=getattr(args, "watchlist", None) or config.get("watchlist"),
            watchlist_file=getattr(args, "watchlist_file", None) or config.get("watchlist_file"),
        )
        summary = result.get("summary", {})
        print("S&P 500 nightly outputs completed.")
        print(f"Movers selected: {summary.get('top_movers_count', 0)}")
        print(f"Complete picks selected: {summary.get('top_picks_complete_count', 0)}")
        print(f"Pending watchlist candidates: {summary.get('top_picks_pending_count', 0)}")
        print(f"Emerging leaders selected: {summary.get('emerging_complete_count', 0)}")
        print(f"Movers: {', '.join(summary.get('movers_tickers', [])) or 'none'}")
        print(f"Picks: {', '.join(summary.get('picks_tickers', [])) or 'none'}")
        print(f"Emerging: {', '.join(summary.get('emerging_selected_tickers', [])) or 'none'}")
        print(f"Provider calls made: {summary.get('provider_calls_made', 0)}")
        output_paths = result.get("output_paths", {}) if isinstance(result.get("output_paths"), dict) else {}
        from projects.alphahunter.nightly.report import write_compat_scanner_reports

        compat_paths = write_compat_scanner_reports(
            result,
            Path(config.get("output_dir", "projects/alphahunter/output/nightly")),
            mode="sp500_nightly",
        )
        output_paths.update({key: str(path) for key, path in compat_paths.items()})
        for key, path in output_paths.items():
            print(f"- {key}: {path}")
        return 0 if not summary.get("errors") else 1
    except Exception as exc:
        print(f"S&P 500 nightly outputs failed: {exc}", file=sys.stderr)
        return 1


def _run_core_watchlist_only(args: argparse.Namespace, config: dict) -> int:
    try:
        result = run_core_watchlist(
            args.core_watchlist_config or config.get("core_watchlist_config_file"),
            target_count=args.core_watchlist_size,
            watchlist=getattr(args, "watchlist", None) or config.get("watchlist"),
            watchlist_file=getattr(args, "watchlist_file", None) or config.get("watchlist_file"),
        )
        summary = result.get("summary", {})
        print("Core 50 watchlist completed.")
        print(f"Selected count: {summary.get('selected_count', 0)}")
        print(f"Sectors represented: {summary.get('sector_coverage_count', 0)}")
        print(f"Provider calls made: {summary.get('provider_calls_made', 0)}")
        for key, path in result.get("output_paths", {}).items():
            print(f"- {key}: {path}")
        return 0
    except Exception as exc:
        print(f"Core 50 watchlist failed: {exc}", file=sys.stderr)
        return 1


def _run_sp500_top5_only(args: argparse.Namespace, config: dict) -> int:
    try:
        result = run_sp500_top5(
            args.core_watchlist_config or config.get("core_watchlist_config_file"),
            top_n=args.sp500_top_n or 5,
            legacy_markdown_reports=bool(getattr(args, "legacy_markdown_reports", False)),
        )
        summary = result.get("summary", {})
        print("S&P 500 Top 5 completed.")
        print(f"Mode: {summary.get('mode', 'sp500_top5')}")
        print(f"Candidates considered: {summary.get('candidates_considered', 0)}")
        print(f"Candidates selected: {summary.get('candidates_selected', 0)}")
        print(f"Deep-dive tickers: {', '.join(summary.get('deep_dive_tickers', [])) or 'none'}")
        print(f"Provider calls made: {summary.get('provider_calls_made', 0)}")
        from projects.alphahunter.nightly.report import write_compat_scanner_reports

        compat_paths = write_compat_scanner_reports(
            result,
            Path(config.get("output_dir", "projects/alphahunter/output/nightly")),
            mode="sp500_top5",
        )
        output_paths = dict(result.get("output_paths") or {})
        output_paths.update({key: str(path) for key, path in compat_paths.items()})
        for key, path in output_paths.items():
            print(f"- {key}: {path}")
        return 0 if not summary.get("errors") else 1
    except Exception as exc:
        print(f"S&P 500 Top 5 failed: {exc}", file=sys.stderr)
        return 1


def _run_sp500_constituents_refresh(args: argparse.Namespace, config: dict) -> int:
    try:
        result = run_sp500_constituent_refresh(args.core_watchlist_config or config.get("core_watchlist_config_file"), max_fmp_calls=args.max_fmp_calls or 1)
        print("S&P 500 constituent refresh completed.")
        print(f"FMP calls made: {result.get('fmp_calls_made', 0)}")
        print(f"Refresh status: {'passed' if result.get('fmp_requests_succeeded') else 'failed'}")
        for key, path in result.get("output_paths", {}).items():
            if "sp500_constituents" in key:
                print(f"- {key}: {path}")
        return 0 if result.get("fmp_requests_succeeded") else 1
    except Exception as exc:
        print(f"S&P 500 constituent refresh failed: {exc}", file=sys.stderr)
        return 1


def _run_live_provider_smoke(args: argparse.Namespace, config: dict) -> int:
    try:
        if __package__ in (None, ""):
            from projects.alphahunter.nightly.providers.env_loader import env_status, load_provider_env
            from projects.alphahunter.nightly.providers.provider_router import ProviderRouter
        else:
            from .providers.env_loader import env_status, load_provider_env
            from .providers.provider_router import ProviderRouter
        load_provider_env()
        provider = args.provider or "fmp"
        if provider == "fmp" and env_status("ALPHAHUNTER_FMP_API_KEY") != "present":
            print("FMP key status: missing. Add QAVOREL_FMP_API_KEY to local .env or OS environment; legacy ALPHAHUNTER_FMP_API_KEY still works.", file=sys.stderr)
            return 1
        router = ProviderRouter(args.provider_config or config.get("provider_config_file"), forced_provider=provider, no_cache=args.no_cache, refresh_cache=args.refresh_cache)
        tickers = ["MSFT", "NVDA"]
        successes = 0
        for ticker in tickers:
            try:
                data = router.fetch_ticker(ticker, config.get("price_history_period", "1y"))
                successes += 1
                print(f"{ticker}: provider={data.primary_provider}, quality={data.data_quality_band or (data.data_quality or {}).get('quality_band')}, fields={len(data.provider_sources)}")
            except Exception as exc:
                print(f"{ticker}: smoke fetch failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        paths = router.write_provider_logs(config.get("output_dir", "projects/alphahunter/output/nightly"))
        print(f"Live provider smoke completed: {successes}/{len(tickers)} succeeded.")
        print("FMP key status:", env_status("ALPHAHUNTER_FMP_API_KEY"))
        print(f"- latest_provider_validation: {paths.get('latest_provider_validation')}")
        return 0 if successes else 1
    except Exception as exc:
        print(f"Live provider smoke failed: {exc}", file=sys.stderr)
        return 1


def _write_run_heartbeat(config: dict, stage: str, *, status: str = "running") -> None:
    path = Path(config.get("output_dir", "projects/alphahunter/output/nightly")) / "scanner_heartbeat.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "status": status,
        "current_stage": stage,
        "provider_mode": config.get("provider_mode"),
        "heartbeat_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "pid": os.getpid(),
    }
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


@contextmanager
def _stage_heartbeat(config: dict, stage: str, *, interval_seconds: int = 30):
    stop = threading.Event()
    _write_run_heartbeat(config, stage)

    def beat() -> None:
        while not stop.wait(interval_seconds):
            _write_run_heartbeat(config, stage)

    thread = threading.Thread(target=beat, name=f"alphahunter-{stage}-heartbeat", daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join(timeout=1)
        _write_run_heartbeat(config, stage)


def _apply_fmp_stable_probe_guard(args: argparse.Namespace, config: dict) -> None:
    provider_mode = str(args.provider_mode or config.get("provider_mode") or "cache-first").strip().lower().replace("_", "-")
    if provider_mode not in {"cache-first", "live", "fmp-live"}:
        return
    if args.allow_unstable_fmp or _fmp_stable_probe_passed():
        return
    message = (
        "FMP stable probe has not passed; falling back to yfinance-only. "
        "Run `python3 -m projects.alphahunter.nightly.run --fmp-stable-probe --symbol AAPL --max-fmp-calls 1` "
        "or pass --allow-unstable-fmp to override."
    )
    if provider_mode == "fmp-live":
        raise SystemExit(message)
    print(message, file=sys.stderr)
    config["provider_mode"] = "yfinance-only"
    args.provider_mode = "yfinance-only"


def _fmp_stable_probe_passed() -> bool:
    path = Path("projects/alphahunter/output/nightly/provider_logs/fmp_stable_probe.json")
    if not path.exists():
        return False
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return False
    return bool(
        payload.get("fmp_live_request_succeeded")
        and payload.get("fmp_endpoint_family") == "stable"
        and int(payload.get("fmp_requests_attempted") or 0) == 1
        and not payload.get("legacy_endpoint_error")
    )


if __name__ == "__main__":
    raise SystemExit(main())
