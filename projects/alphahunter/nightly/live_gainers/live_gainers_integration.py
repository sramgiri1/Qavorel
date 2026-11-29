"""Integration entry point for live gainer discovery."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.nightly.core_watchlist.core_watchlist_config import load_core_watchlist_config
from projects.alphahunter.nightly.core_watchlist.sp500_constituents import load_sp500_constituents

from .live_gainers_config import parse_seed_tickers, resolve_live_gainers_config
from .live_gainers_normalizer import normalize_gainer_row
from .live_gainers_provider import fetch_etrade_computed_quotes, fetch_yfinance_day_gainers, fetch_yfinance_seed_quotes, load_local_provider_cache_gainers
from .live_gainers_quality import run_live_gainers_quality
from .live_gainers_renderer import write_live_gainer_outputs
from .live_gainers_selector import apply_gainer_filters, select_gainers


def run_live_gainers(
    config_path: str | Path | None = None,
    *,
    provider_mode: str = "cache-first",
    seed_tickers: str | list[str] | None = None,
    max_live_gainer_provider_calls: int | None = None,
    progress: bool = False,
    provider_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    core_config = load_core_watchlist_config(config_path)
    cfg = resolve_live_gainers_config(
        core_config,
        provider_mode=provider_mode,
        max_live_gainer_provider_calls=max_live_gainer_provider_calls,
    )
    started = _utc_now()
    seeds = parse_seed_tickers(seed_tickers)
    constituents, constituent_meta = load_sp500_constituents(core_config)
    sp500_members = {
        item.ticker: {"company_name": item.company_name, "sector": item.sector, "industry": item.industry}
        for item in constituents
        if item.ticker
    }
    warnings: list[str] = []
    diagnostics: list[dict[str, Any]] = []
    rows: list[dict[str, Any]] = []
    provider_source = "none"
    calls_made = 0
    discovery_attempted = True
    live_allowed = provider_mode in {"live", "cache-first", "yfinance-only", "fmp-live"}
    if progress:
        print(f"[Qavorel] Live gainers: starting discovery with provider_mode={provider_mode}.")
    if live_allowed:
        etrade_rows: list[dict[str, Any]] = []
        etrade_diag: dict[str, Any] = {}
        etrade_cfg = (provider_config or {}).get("etrade_market_data") if isinstance((provider_config or {}).get("etrade_market_data"), dict) else {}
        etrade_enabled = bool(etrade_cfg.get("enabled", bool(provider_config and provider_config.get("market_data_primary") in {"etrade", "auto"})))
        if etrade_enabled:
            max_quote_calls = int(etrade_cfg.get("max_quote_calls_per_run") or max_live_gainer_provider_calls or 40)
            sp500_symbols = list(sp500_members)[: max_quote_calls * int(etrade_cfg.get("batch_size") or 25)]
            etrade_symbols = _dedupe_symbols([*seeds, *sp500_symbols])
            etrade_rows, etrade_warnings, etrade_diag = fetch_etrade_computed_quotes(
                etrade_symbols,
                provider_mode=provider_mode,
                provider_config=provider_config,
                max_quote_calls=max_quote_calls,
            )
            warnings.extend(etrade_warnings)
            calls_made += int(etrade_diag.get("etrade_quote_calls_attempted") or etrade_diag.get("provider_calls_made") or 0)
            rows.extend(etrade_rows)
            if etrade_rows:
                provider_source = "etrade_computed_quotes"
        market_rows, screen_warnings = fetch_yfinance_day_gainers(count=int(cfg.get("top_market_gainers_count", 25) or 25))
        calls_made += 1
        warnings.extend(screen_warnings)
        rows.extend(market_rows)
        provider_source = "yfinance_day_gainers" if market_rows else provider_source
        remaining_budget = max(0, int(cfg.get("max_live_gainer_provider_calls") or 25) - calls_made)
        seed_fetch = seeds[:remaining_budget] if bool(cfg.get("include_manual_seed_tickers", True)) else []
        seed_rows, seed_warnings = fetch_yfinance_seed_quotes(seed_fetch)
        calls_made += len(seed_fetch)
        warnings.extend(seed_warnings)
        rows.extend(seed_rows)
        if seed_rows:
            provider_source = "yfinance_day_gainers+seed_quotes" if provider_source != "none" else "yfinance_seed_quotes"
    if not rows or provider_mode in {"cache-first", "cache-only", "local-outputs-only"}:
        cache_rows, cache_warnings = load_local_provider_cache_gainers(limit=200)
        warnings.extend(cache_warnings)
        rows.extend(cache_rows)
        if cache_rows and provider_source == "none":
            provider_source = "local_provider_cache"
    candidates = []
    for row in rows:
        row_source = str(row.get("provider_source") or provider_source or "unknown")
        freshness = "live" if live_allowed and (row_source in {"etrade_computed_quotes", "yfinance_day_gainers", "yfinance_seed_quotes"} or row_source.startswith("yfinance")) else "cache"
        item = normalize_gainer_row(row, sp500_members=sp500_members, provider_source=row_source, freshness_status=freshness)
        if item:
            candidates.append(item)
    candidates = _dedupe_candidates(candidates)
    accepted, filter_diagnostics = apply_gainer_filters(
        candidates,
        min_price=float(cfg.get("min_price") or 3),
        min_dollar_volume=float(cfg.get("min_dollar_volume") or 10_000_000),
    )
    diagnostics.extend(filter_diagnostics)
    selected = select_gainers(
        accepted,
        market_count=int(cfg.get("top_market_gainers_count", 25) or 25),
        sp500_count=int(cfg.get("top_sp500_gainers_count", 25) or 25),
    )
    sp500_selected = {item.ticker for item in selected["sp500_gainers"]}
    market_selected = {item.ticker for item in selected["market_gainers"]}
    for item in selected["sp500_gainers"]:
        item.selected_as_mover = True
    for item in selected["market_gainers"]:
        item.selected_as_emerging_candidate = True
    seed_analysis = _manual_seed_analysis(seeds, candidates, sp500_selected, market_selected)
    payload = {
        "generated_at": started,
        "market_gainers": [item.to_dict() for item in selected["market_gainers"]],
        "sp500_gainers": [item.to_dict() for item in selected["sp500_gainers"]],
        "ranked_candidates": [item.to_dict() for item in selected["ranked"]],
        "diagnostics": {
            "discovery_attempted": discovery_attempted,
            "provider_source": provider_source,
            "warnings": warnings,
            "filter_diagnostics": diagnostics,
            "manual_seed_tickers": seeds,
            "manual_seed_analysis": seed_analysis,
            "constituent_source": constituent_meta,
            "provider_budget_cap": int(cfg.get("max_live_gainer_provider_calls") or 25),
            "provider_calls_made": calls_made,
            "fmp_calls_made": 0,
            "etrade_diagnostics": etrade_diag if "etrade_diag" in locals() else {},
        },
        "summary": {
            "generated_at": started,
            "status": "completed",
            "discovery_attempted": discovery_attempted,
            "provider_source": provider_source,
            "symbols_considered": len(candidates),
            "eligible_market_gainers": len([item for item in accepted if item.eligible_for_market_movers]),
            "eligible_sp500_gainers": len([item for item in accepted if item.eligible_for_sp500_movers]),
            "market_gainers_selected": len(selected["market_gainers"]),
            "sp500_gainers_selected": len(selected["sp500_gainers"]),
            "market_gainer_tickers": [item.ticker for item in selected["market_gainers"]],
            "sp500_gainer_tickers": [item.ticker for item in selected["sp500_gainers"]],
            "manual_seed_tickers": seeds,
            "manual_seed_found": [item["ticker"] for item in seed_analysis if item.get("found")],
            "minimum_symbols_expected": 1,
            "provider_budget_exhausted": calls_made >= int(cfg.get("max_live_gainer_provider_calls") or 25) and bool(seeds),
            "provider_calls_made": calls_made,
            "fmp_calls_made": 0,
        },
        "warnings": warnings,
        "errors": [],
    }
    output_paths = write_live_gainer_outputs(payload)
    output_paths.update(_write_etrade_computed_gainer_outputs(payload))
    quality = run_live_gainers_quality()
    payload["quality"] = quality
    payload["output_paths"] = output_paths
    if progress:
        print(
            f"[Qavorel] Live gainers: considered {len(candidates)} symbol(s), "
            f"selected {len(selected['sp500_gainers'])} S&P 500 gainer(s)."
        )
    return payload


def _dedupe_candidates(rows):
    by_ticker = {}
    for item in rows:
        current = by_ticker.get(item.ticker)
        if current is None or (item.percent_change or 0) > (current.percent_change or 0):
            by_ticker[item.ticker] = item
    return list(by_ticker.values())


def _dedupe_symbols(values: list[str]) -> list[str]:
    output: list[str] = []
    for value in values:
        symbol = str(value or "").strip().upper()
        if symbol and symbol not in output:
            output.append(symbol)
    return output


def _write_etrade_computed_gainer_outputs(payload: dict[str, Any]) -> dict[str, str]:
    out = Path("projects/alphahunter/output/nightly/live_gainers")
    out.mkdir(parents=True, exist_ok=True)
    sp500 = {
        "generated_at": payload.get("generated_at"),
        "provider_source": "etrade_computed_quotes",
        "sp500_gainers": [item for item in payload.get("sp500_gainers", []) if item.get("provider_source") == "etrade_computed_quotes"],
    }
    market = {
        "generated_at": payload.get("generated_at"),
        "provider_source": "etrade_computed_quotes",
        "market_gainers": [item for item in payload.get("market_gainers", []) if item.get("provider_source") == "etrade_computed_quotes"],
    }
    sp500_json = out / "etrade_computed_sp500_gainers.json"
    market_json = out / "etrade_computed_market_gainers.json"
    sp500_json.write_text(json.dumps(sp500, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    market_json.write_text(json.dumps(market, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return {"etrade_computed_sp500_gainers_json": str(sp500_json), "etrade_computed_market_gainers_json": str(market_json)}


def _manual_seed_analysis(seeds: list[str], candidates, sp500_selected: set[str], market_selected: set[str]) -> list[dict[str, Any]]:
    by_ticker = {item.ticker: item for item in candidates}
    output = []
    for ticker in seeds:
        item = by_ticker.get(ticker)
        if not item:
            output.append({"ticker": ticker, "found": False, "sp500_member": False, "selected_as_mover": False, "reason": "Seed ticker was not returned by provider/cache."})
            continue
        if item.ticker in sp500_selected:
            reason = "selected as S&P 500 mover"
        elif item.sp500_member:
            reason = "analyzed but not selected as S&P 500 mover"
        elif item.ticker in market_selected:
            reason = "not S&P 500; available as market/emerging gainer"
        else:
            reason = "analyzed but filtered from selected gainer lists"
        output.append(
            {
                "ticker": ticker,
                "found": True,
                "sp500_member": item.sp500_member,
                "selected_as_mover": item.ticker in sp500_selected,
                "selected_as_market_gainer": item.ticker in market_selected,
                "percent_change": item.percent_change,
                "reason": reason,
            }
        )
    return output


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
