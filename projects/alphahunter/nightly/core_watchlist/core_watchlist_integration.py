"""CLI/report integration for Core 50 watchlists."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from ..config import resolve_path
from .core_watchlist_builder import build_core_watchlist
from .core_watchlist_config import load_core_watchlist_config
from .core_watchlist_renderer import write_core_watchlist_outputs
from .sp500_constituents import refresh_sp500_constituents
from .top5_selector import select_sp500_top5
from ..sp500_movers.sp500_movers_integration import run_sp500_movers
from ..emerging_leaders.emerging_integration import run_emerging_leaders
from ..live_gainers.live_gainers_integration import run_live_gainers
from ..news_catalysts.news_config import NewsCatalystConfig
from ..news_catalysts.news_integration import apply_news_gate_to_sp500_payload


def run_core_watchlist(
    config_path: str | Path | None = None,
    *,
    target_count: int | None = None,
    watchlist: str | list[str] | None = None,
    watchlist_file: str | Path | None = None,
) -> dict[str, Any]:
    config = load_core_watchlist_config(config_path)
    if watchlist:
        config["watchlist"] = watchlist
    if watchlist_file:
        config["watchlist_file"] = str(watchlist_file)
    payload = build_core_watchlist(config, target_count=target_count)
    output_paths = write_core_watchlist_outputs(payload, config)
    payload["output_paths"] = output_paths
    _append_to_latest_report(payload.get("summary", {}), output_paths.get("core_watchlist_md", ""))
    return payload


def run_sp500_constituent_refresh(config_path: str | Path | None = None, *, max_fmp_calls: int = 1) -> dict[str, Any]:
    config = load_core_watchlist_config(config_path)
    return refresh_sp500_constituents(config, max_fmp_calls=max_fmp_calls)


def run_sp500_top5(config_path: str | Path | None = None, *, top_n: int = 5, legacy_markdown_reports: bool = False) -> dict[str, Any]:
    config = load_core_watchlist_config(config_path)
    output_dir = Path(config.get("output", {}).get("core_watchlist_json", "projects/alphahunter/output/nightly/core_watchlist/latest_core_watchlist.json")).parent
    return select_sp500_top5(top_n=top_n, output_dir=output_dir, legacy_markdown_reports=legacy_markdown_reports)


def run_sp500_nightly_outputs(
    config_path: str | Path | None = None,
    *,
    top_movers: int = 5,
    top_picks: int = 5,
    emerging_enabled: bool = True,
    emerging_top_n: int = 5,
    emerging_universe: str | None = None,
    emerging_config_path: str | Path | None = None,
    legacy_markdown_reports: bool = False,
    live_gainers_enabled: bool = True,
    provider_mode: str = "cache-first",
    seed_gainer_tickers: str | list[str] | None = None,
    max_live_gainer_provider_calls: int | None = None,
    progress: bool = False,
    news_catalyst_config: NewsCatalystConfig | None = None,
    provider_config: dict[str, Any] | None = None,
    watchlist: str | list[str] | None = None,
    watchlist_file: str | Path | None = None,
    bootstrap_missing_inputs: bool = True,
) -> dict[str, Any]:
    bootstrap_meta: dict[str, Any] = {}
    if bootstrap_missing_inputs:
        from .nightly_bootstrap import bootstrap_sp500_nightly_inputs

        bootstrap_meta = bootstrap_sp500_nightly_inputs(
            core_config_path=config_path,
            provider_mode=provider_mode,
            watchlist=watchlist,
            watchlist_file=watchlist_file,
        )
    if watchlist or watchlist_file:
        run_core_watchlist(config_path, watchlist=watchlist, watchlist_file=watchlist_file)
    live_gainers = (
        run_live_gainers(
            config_path,
            provider_mode=provider_mode,
            seed_tickers=seed_gainer_tickers,
            max_live_gainer_provider_calls=max_live_gainer_provider_calls,
            progress=progress,
            provider_config=provider_config,
        )
        if live_gainers_enabled
        else {}
    )
    movers = run_sp500_movers({"include_live_gainers": bool(live_gainers_enabled)}, count=top_movers)
    picks = run_sp500_top5(config_path, top_n=top_picks, legacy_markdown_reports=legacy_markdown_reports)
    emerging = (
        run_emerging_leaders(
            emerging_config_path,
            top_n=emerging_top_n,
            universe=emerging_universe,
            watchlist=watchlist,
            watchlist_file=watchlist_file,
        )
        if emerging_enabled
        else {}
    )
    result_payload = {
        "mode": "sp500_nightly",
        "movers": movers,
        "picks": picks,
        "emerging_leaders": emerging,
        "bootstrap": bootstrap_meta,
    }
    news_gate: dict[str, Any] = {}
    if news_catalyst_config and news_catalyst_config.enabled:
        news_gate = apply_news_gate_to_sp500_payload(result_payload, config=news_catalyst_config, provider_config=provider_config or {})
    output_paths: dict[str, Any] = {}
    for payload in (live_gainers, movers, picks, emerging, news_gate):
        paths = payload.get("output_paths", {}) if isinstance(payload.get("output_paths"), dict) else {}
        output_paths.update(paths)
    output_paths.update(movers.get("summary", {}).get("output_paths", {}) if isinstance(movers.get("summary", {}).get("output_paths"), dict) else {})
    output_paths.update(picks.get("summary", {}).get("output_paths", {}) if isinstance(picks.get("summary", {}).get("output_paths"), dict) else {})
    output_paths.update(emerging.get("summary", {}).get("output_paths", {}) if isinstance(emerging.get("summary", {}).get("output_paths"), dict) else {})
    emerging_summary = emerging.get("summary", {}) if isinstance(emerging.get("summary"), dict) else {}
    result_payload.update({
        "output_paths": output_paths,
        "summary": {
            "top_movers_count": movers.get("summary", {}).get("movers_selected", 0),
            "top_picks_requested": top_picks,
            "top_picks_complete_count": picks.get("summary", {}).get("complete_setup_count", 0),
            "top_picks_pending_count": picks.get("summary", {}).get("pending_candidate_count", 0),
            "emerging_leaders_enabled": bool(emerging_enabled),
            "emerging_leaders_default_enabled": bool(emerging_enabled),
            "emerging_top_n_requested": emerging_top_n if emerging_enabled else 0,
            "emerging_candidates_considered": emerging_summary.get("emerging_candidates_considered", 0),
            "emerging_complete_count": emerging_summary.get("emerging_complete_count", 0),
            "emerging_selected_tickers": emerging_summary.get("emerging_selected_tickers", []),
            "emerging_rejected_count": emerging_summary.get("emerging_rejected_count", 0),
            "emerging_top_rejection_reasons": emerging_summary.get("emerging_top_rejection_reasons", {}),
            "emerging_report_attached": bool(emerging_enabled),
            "emerging_provider_calls_made": emerging_summary.get("provider_calls_made", 0),
            "emerging_fmp_calls_made": emerging_summary.get("fmp_calls_made", 0),
            "movers_tickers": movers.get("summary", {}).get("movers_tickers", []),
            "picks_tickers": picks.get("summary", {}).get("deep_dive_tickers", []),
            "pending_watchlist_tickers": picks.get("summary", {}).get("pending_tickers", []),
            "live_gainers_enabled": bool(live_gainers_enabled),
            "live_gainers_provider_source": live_gainers.get("summary", {}).get("provider_source") if isinstance(live_gainers.get("summary"), dict) else None,
            "live_gainers_symbols_considered": live_gainers.get("summary", {}).get("symbols_considered") if isinstance(live_gainers.get("summary"), dict) else None,
            "live_sp500_gainer_tickers": live_gainers.get("summary", {}).get("sp500_gainer_tickers", []) if isinstance(live_gainers.get("summary"), dict) else [],
            "live_market_gainer_tickers": live_gainers.get("summary", {}).get("market_gainer_tickers", []) if isinstance(live_gainers.get("summary"), dict) else [],
            "manual_seed_gainer_tickers": live_gainers.get("summary", {}).get("manual_seed_tickers", []) if isinstance(live_gainers.get("summary"), dict) else [],
            "provider_calls_made": 0,
            "fmp_calls_made": 0,
            "news_catalyst_check_enabled": bool(news_gate),
            "news_provider_calls_made": news_gate.get("news_provider_calls_made", 0) if isinstance(news_gate, dict) else 0,
            "news_output_paths": news_gate.get("output_paths", {}) if isinstance(news_gate, dict) else {},
        },
    })
    return result_payload


def core_universe_path(config_path: str | Path | None = None) -> str:
    config = load_core_watchlist_config(config_path)
    return str(resolve_path(config.get("output", {}).get("core_watchlist_universe_txt", "projects/alphahunter/output/nightly/core_watchlist/core_50_universe.txt")))


def _append_to_latest_report(summary: dict[str, Any], report_path: str) -> None:
    json_path = resolve_path("projects/alphahunter/output/nightly/latest_report.json")
    if json_path.exists():
        try:
            payload = json.loads(json_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            payload = {}
        payload["core_watchlist_summary"] = summary
        payload["core_watchlist_report_path"] = report_path
        json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    md_path = json_path.with_suffix(".md")
    if not md_path.exists():
        return
    section = "\n".join(
        [
            "## Core 50 Watchlist",
            "",
            f"- Selected count: {summary.get('selected_count', 0)}",
            f"- Sectors represented: {summary.get('sector_coverage_count', 0)}",
            f"- Top liquidity: {', '.join(summary.get('top_liquidity', [])[:5]) or 'n/a'}",
            f"- Provider calls made: {summary.get('provider_calls_made', 0)}",
            f"- Full Core 50 report: {report_path}",
            "",
        ]
    )
    text = md_path.read_text(encoding="utf-8")
    if "## Core 50 Watchlist" in text:
        text = re.sub(r"## Core 50 Watchlist\n.*?(?=\n## |\Z)", section.rstrip(), text, count=1, flags=re.S)
    else:
        marker = "## Disclaimer"
        text = text.replace(marker, section + marker) if marker in text else text + "\n\n" + section
    md_path.write_text(text, encoding="utf-8")
