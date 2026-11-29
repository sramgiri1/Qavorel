"""Candidate pool extraction for requested-count fill."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def sp500_setup_pool(bundle: Any, current_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    payload = _payload(bundle, "sp500_top_picks_json") or _payload(bundle, "sp500_top5_json")
    rows = []
    rows.extend(_with_pool(current_items, "current_email_section"))
    if isinstance(payload.get("ranked_candidates"), list):
        rows.extend(_with_pool((row for row in payload["ranked_candidates"] if isinstance(row, dict)), "latest_sp500_ranked_candidates"))
    if isinstance(payload.get("top5"), list):
        rows.extend(_with_pool((row for row in payload["top5"] if isinstance(row, dict)), "latest_completed_sp500_setups"))
    plans = _payload(bundle, "research_plans_json")
    if isinstance(plans.get("cards"), list):
        rows.extend(_with_pool((row for row in plans["cards"] if isinstance(row, dict)), "research_plan_candidates"))
    core = _payload(bundle, "core_watchlist_json")
    for key in ("selected", "records"):
        if isinstance(core.get(key), list):
            rows.extend(_with_pool((_setup_seed_from_core(row) for row in core[key] if isinstance(row, dict)), f"core_watchlist_{key}"))
    technical = _payload(bundle, "technical_signals_json")
    for key in ("composites", "signals"):
        if isinstance(technical.get(key), list):
            rows.extend(_with_pool((_setup_seed_from_technical(row) for row in technical[key] if isinstance(row, dict)), f"technical_{key}"))
    live_sp500 = _payload(bundle, "live_sp500_gainers_json")
    if isinstance(live_sp500.get("gainers"), list):
        rows.extend(_with_pool((_setup_seed_from_gainer(row) for row in live_sp500["gainers"] if isinstance(row, dict)), "live_sp500_gainer_seeds"))
    computed = _read_json("projects/alphahunter/output/nightly/live_gainers/etrade_computed_sp500_gainers.json")
    for key in ("sp500_gainers", "gainers"):
        if isinstance(computed.get(key), list):
            rows.extend(_with_pool((_setup_seed_from_gainer(row) for row in computed[key] if isinstance(row, dict)), "etrade_quote_computed_sp500_gainers"))
    return _dedupe(rows)


def emerging_pool(bundle: Any, current_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    payload = _payload(bundle, "emerging_leaders_json")
    rows = []
    rows.extend(_with_pool(current_items, "current_email_section"))
    for key in ("ranked_candidates", "emerging_leaders", "diagnostics", "pending_candidates"):
        if isinstance(payload.get(key), list):
            rows.extend(_with_pool((_emerging_row_from_maybe_diagnostic(row) for row in payload[key] if isinstance(row, dict)), f"emerging_{key}"))
    diag_payload = _payload(bundle, "emerging_leader_diagnostics_json") or _read_json("projects/alphahunter/output/nightly/emerging_leaders/emerging_leader_diagnostics.json")
    if isinstance(diag_payload.get("diagnostics"), list):
        rows.extend(_with_pool((_emerging_row_from_maybe_diagnostic(row) for row in diag_payload["diagnostics"] if isinstance(row, dict)), "emerging_diagnostics_candidates"))
    for raw_key in ("live_market_gainers_json", "live_sp500_gainers_json"):
        live_payload = _payload(bundle, raw_key)
        if isinstance(live_payload.get("gainers"), list):
            rows.extend(_with_pool((_emerging_seed_from_gainer(row) for row in live_payload["gainers"] if isinstance(row, dict)), raw_key))
    computed_market = _read_json("projects/alphahunter/output/nightly/live_gainers/etrade_computed_market_gainers.json")
    computed_sp500 = _read_json("projects/alphahunter/output/nightly/live_gainers/etrade_computed_sp500_gainers.json")
    for payload_name, live_payload in (("etrade_computed_market_gainers", computed_market), ("etrade_computed_sp500_gainers", computed_sp500)):
        for key in ("market_gainers", "sp500_gainers", "gainers"):
            if isinstance(live_payload.get(key), list):
                rows.extend(_with_pool((_emerging_seed_from_gainer(row) for row in live_payload[key] if isinstance(row, dict)), payload_name))
    core = _payload(bundle, "core_watchlist_json")
    for key in ("selected", "records"):
        if isinstance(core.get(key), list):
            rows.extend(_with_pool((_emerging_seed_from_core(row) for row in core[key] if isinstance(row, dict)), f"core_watchlist_{key}"))
    plans = _payload(bundle, "research_plans_json")
    if isinstance(plans.get("cards"), list):
        rows.extend(_with_pool((_emerging_seed_from_plan(row) for row in plans["cards"] if isinstance(row, dict)), "research_plan_theme_candidates"))
    return _dedupe(rows)


def mover_pool(bundle: Any, current_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    payload = _payload(bundle, "sp500_movers_json")
    rows = []
    rows.extend(_with_pool(current_items, "current_email_section"))
    if isinstance(payload.get("movers"), list):
        rows.extend(_with_pool((row for row in payload["movers"] if isinstance(row, dict)), "latest_sp500_movers"))
    for raw_key, pool_name in (
        ("live_sp500_gainers_json", "live_gainers"),
        ("live_market_gainers_json", "live_market_gainers"),
    ):
        live_payload = _payload(bundle, raw_key)
        if isinstance(live_payload.get("gainers"), list):
            rows.extend(_with_pool((_mover_from_gainer(row, pool_name) for row in live_payload["gainers"] if isinstance(row, dict) and row.get("sp500_member", True)), pool_name))
    for path, pool_name in (
        ("projects/alphahunter/output/nightly/live_gainers/etrade_computed_sp500_gainers.json", "etrade_quote_computed"),
        ("projects/alphahunter/output/nightly/live_gainers/latest_sp500_gainers.json", "yfinance_quote_computed"),
    ):
        live_payload = _read_json(path)
        for key in ("sp500_gainers", "gainers"):
            if isinstance(live_payload.get(key), list):
                rows.extend(_with_pool((_mover_from_gainer(row, pool_name) for row in live_payload[key] if isinstance(row, dict)), pool_name))
    core = _payload(bundle, "core_watchlist_json")
    for key in ("selected", "records"):
        if isinstance(core.get(key), list):
            rows.extend(_with_pool((_mover_from_core(row) for row in core[key] if isinstance(row, dict)), f"local_cache_computed_{key}"))
    return _dedupe(rows)


def _payload(bundle: Any, key: str) -> dict[str, Any]:
    raw = getattr(bundle, "raw", {}) if hasattr(bundle, "raw") else {}
    value = raw.get(key) if isinstance(raw, dict) else {}
    return value if isinstance(value, dict) else {}


def _read_json(path: str) -> dict[str, Any]:
    source = Path(path)
    if not source.exists():
        return {}
    try:
        data = json.loads(source.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def _with_pool(rows: Any, pool_name: str) -> list[dict[str, Any]]:
    output: list[dict[str, Any]] = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        item = dict(row)
        item.setdefault("fill_pool_name", pool_name)
        output.append(item)
    return output


def _dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    by_ticker: dict[str, dict[str, Any]] = {}
    output = []
    for index, row in enumerate(rows, start=1):
        ticker = str(row.get("ticker") or "").upper()
        if not ticker:
            continue
        pool_name = str(row.get("fill_pool_name") or row.get("mover_fill_source") or "unknown")
        if ticker in seen:
            existing = by_ticker.get(ticker)
            if existing is not None:
                pools = list(existing.get("available_source_pools") or [])
                if pool_name and pool_name not in pools:
                    pools.append(pool_name)
                existing["available_source_pools"] = pools
                _merge_live_duplicate_fields(existing, row)
            continue
        seen.add(ticker)
        item = dict(row)
        item.setdefault("rank_before_sector_balance", item.get("rank") or index)
        item.setdefault("available_source_pools", [pool_name] if pool_name else [])
        by_ticker[ticker] = item
        output.append(item)
    output.sort(key=_sort_key)
    return output


def _merge_live_duplicate_fields(existing: dict[str, Any], duplicate: dict[str, Any]) -> None:
    pool_name = str(duplicate.get("fill_pool_name") or duplicate.get("mover_fill_source") or "")
    if not ("live" in pool_name or "computed" in pool_name or "etrade" in pool_name or "yfinance" in pool_name):
        return
    for key in (
        "percent_change_1d",
        "relative_volume",
        "atr_move",
        "mover_score",
        "quote_provider",
        "quote_status",
        "quote_freshness_status",
        "price_freshness",
        "latest_price",
        "current_price",
    ):
        value = duplicate.get(key)
        if value is not None and value != "":
            existing.setdefault(key, value)
    existing["live_duplicate_source_seen"] = True


def _sort_key(item: dict[str, Any]) -> tuple[float, int]:
    final_score = _number(item.get("final_setup_score"))
    if final_score is not None:
        return (-final_score, int(_number(item.get("rank_after_news")) or item.get("rank") or 9999))
    rank_after_news = _number(item.get("rank_after_news"))
    if rank_after_news is not None:
        return (0.0, int(rank_after_news))
    return (1.0, int(_number(item.get("rank_before_sector_balance")) or _number(item.get("rank")) or 9999))


def _number(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value).replace(",", "").strip())
    except ValueError:
        return None


def _setup_seed_from_gainer(row: dict[str, Any]) -> dict[str, Any]:
    return {
        **row,
        "ticker": row.get("ticker"),
        "company_name": row.get("company_name"),
        "sector": row.get("sector"),
        "signal": "WATCH",
        "setup_type": "Catalyst Mover Review",
        "plan_status": "Needs plan repair",
        "complete_research_setup": False,
        "source_candidate_type": "live_gainer_seed",
        "rank_before_sector_balance": row.get("rank") or 500,
    }


def _setup_seed_from_core(row: dict[str, Any]) -> dict[str, Any]:
    price = _number(row.get("latest_price") or row.get("current_price"))
    return {
        **row,
        "ticker": row.get("ticker"),
        "company_name": row.get("company_name"),
        "sector": row.get("sector"),
        "signal": "WATCH",
        "setup_type": "Core Watchlist Setup Repair",
        "plan_status": "Needs plan repair",
        "current_price": price,
        "price_freshness": "fresh" if price else row.get("price_freshness"),
        "source_candidate_type": "core_watchlist_seed",
        "rank_before_sector_balance": row.get("overall_rank") or row.get("rank") or row.get("sector_rank") or 600,
    }


def _setup_seed_from_technical(row: dict[str, Any]) -> dict[str, Any]:
    return {
        **row,
        "ticker": row.get("ticker"),
        "company_name": row.get("company_name"),
        "signal": "WATCH",
        "setup_type": "Technical Confirmation Setup Repair",
        "plan_status": "Needs plan repair",
        "price_freshness": row.get("price_data_freshness") or row.get("price_freshness"),
        "volume_confirmation": "Positive" if "volume_confirmed" in " ".join(str(v) for v in row.get("volume_signals", [])) else row.get("volume_confirmation"),
        "atr_check": "Realistic",
        "rank_before_sector_balance": row.get("rank") or 650,
    }


def _emerging_seed_from_gainer(row: dict[str, Any]) -> dict[str, Any]:
    return {
        **row,
        "ticker": row.get("ticker"),
        "company_name": row.get("company_name"),
        "sector": row.get("sector"),
        "theme": row.get("sector") or "Unknown / Other",
        "setup_type": "Catalyst Mover Review",
        "pre_breakout_stage": "Watch-First",
        "completion_status": "incomplete",
        "source_candidate_type": "live_gainer_seed",
        "rank_before_sector_balance": row.get("rank") or 500,
    }


def _emerging_seed_from_core(row: dict[str, Any]) -> dict[str, Any]:
    price = _number(row.get("latest_price") or row.get("current_price"))
    return {
        **row,
        "ticker": row.get("ticker"),
        "company_name": row.get("company_name"),
        "sector": row.get("sector"),
        "theme": row.get("sector") or row.get("industry") or "Theme Watch",
        "setup_type": "Theme Watch",
        "pre_breakout_stage": "Watch-First",
        "completion_status": "incomplete",
        "current_price": price,
        "source_candidate_type": "core_watchlist_emerging_seed",
        "rank_before_sector_balance": row.get("overall_rank") or row.get("rank") or 700,
    }


def _emerging_seed_from_plan(row: dict[str, Any]) -> dict[str, Any]:
    return {
        **row,
        "theme": row.get("theme") or row.get("sector") or row.get("setup_family") or "Theme Watch",
        "pre_breakout_stage": row.get("pre_breakout_stage") or row.get("setup_type") or "Watch-First",
        "completion_status": row.get("completion_status") or ("complete" if row.get("target_1") and row.get("target_2") else "incomplete"),
        "breakout_level": row.get("breakout_level") or row.get("trigger_price") or row.get("ideal_entry_high"),
        "rank_before_sector_balance": row.get("rank") or row.get("setup_quality_score") or 750,
    }


def _emerging_row_from_maybe_diagnostic(row: dict[str, Any]) -> dict[str, Any]:
    candidate = row.get("candidate") if isinstance(row.get("candidate"), dict) else row
    item = dict(candidate)
    item.setdefault("fill_diagnostic_reason", row.get("rejected_reason") or row.get("recommended_fix"))
    return item


def _mover_from_gainer(row: dict[str, Any], source: str) -> dict[str, Any]:
    pct = _number(row.get("percent_change") or row.get("percent_change_1d") or row.get("changesPercentage"))
    return {
        **row,
        "ticker": row.get("ticker") or row.get("symbol"),
        "company_name": row.get("company_name") or row.get("name"),
        "current_price": row.get("current_price") or row.get("price"),
        "percent_change_1d": pct,
        "mover_score": row.get("mover_score") or abs(pct or 0),
        "mover_fill_source": source,
        "rank_before_sector_balance": row.get("rank") or 200,
    }


def _mover_from_core(row: dict[str, Any]) -> dict[str, Any]:
    return {
        **row,
        "ticker": row.get("ticker"),
        "company_name": row.get("company_name"),
        "current_price": row.get("latest_price"),
        "percent_change_1d": row.get("percent_change_1d") or row.get("return_1d") or 0,
        "mover_score": row.get("technical_volume_score") or row.get("core_watchlist_score") or 0,
        "mover_fill_source": "local_cache_computed",
        "data_freshness": "local cache fallback",
        "rank_before_sector_balance": row.get("overall_rank") or row.get("rank") or 900,
    }
