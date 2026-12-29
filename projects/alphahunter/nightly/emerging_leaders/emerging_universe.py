"""Local universe loading for Emerging Leaders."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from ..config import resolve_path
from ..core_watchlist.eligibility import average_dollar_volume, evaluate_emerging_eligibility
from ..core_watchlist.provider_cache_loader import load_provider_cache
from ..core_watchlist.watchlist_controls import filter_rows_by_controls, load_watchlist_controls, normalize_ticker


def load_emerging_context(config: dict[str, Any], *, universe: str | None = None) -> dict[str, Any]:
    inputs = config.get("input_files", {}) if isinstance(config.get("input_files"), dict) else {}
    warnings: list[str] = []
    errors: list[str] = []
    core = _load_json(inputs.get("core_watchlist_json", "projects/alphahunter/output/nightly/core_watchlist/latest_core_watchlist.json"), warnings, errors)
    plans = _load_json(inputs.get("research_plans_json", "projects/alphahunter/output/nightly/research_plans/latest_research_plans.json"), warnings, errors)
    technical = _load_json(inputs.get("technical_signals_json", "projects/alphahunter/output/nightly/technical_indicators/latest_technical_signals.json"), warnings, errors)
    signals = _load_json(inputs.get("directional_signals_json", "projects/alphahunter/output/nightly/directional_signals/latest_directional_signals.json"), warnings, errors)
    sector_watchlists = _load_json(inputs.get("sector_watchlist_json", "projects/alphahunter/output/nightly/sector_watchlists/latest_sector_watchlists.json"), warnings, errors)
    catalysts = _load_json(inputs.get("catalysts_json", "projects/alphahunter/output/nightly/news/latest_catalysts.json"), warnings, errors)
    freshness = _load_json(inputs.get("freshness_json", "projects/alphahunter/output/nightly/freshness/latest_freshness.json"), warnings, errors)
    rows = core_rows(core)
    for row in rows:
        if row.get("emerging_rank_score") in {None, ""}:
            history = price_history_from_core(row)
            row["emerging_rank_score"] = _emerging_rank_score(
                _num(row.get("latest_price")),
                history,
                _num(row.get("median_dollar_volume_63d")) or average_dollar_volume(history, 20),
                _num(row.get("market_cap")),
            )
    universe_meta = {"broad_universe_merged": False, "broad_universe_added": 0, "broad_universe_excluded": []}
    if _should_merge_broad_universe(config, universe):
        rows, universe_meta = merge_broad_universe(rows, config, warnings)
    controls = load_watchlist_controls({**config, **(config.get("watchlist_controls") or {})} if isinstance(config.get("watchlist_controls"), dict) else config)
    rows, control_rejections = filter_rows_by_controls(rows, controls)
    universe_meta["watchlist_rejections"] = control_rejections
    universe_meta["watchlist_restricted"] = bool(controls.get("watchlist_restricted"))
    return {
        "core_payload": core,
        "core_rows": rows,
        "plans_by_ticker": by_ticker(plans.get("cards", []) if isinstance(plans, dict) else []),
        "technical_by_ticker": by_ticker(technical.get("composites", []) if isinstance(technical, dict) else []),
        "signals_by_ticker": by_ticker(signals.get("signals", []) if isinstance(signals, dict) else []),
        "freshness_by_ticker": freshness_by_ticker(freshness),
        "sector_watchlists": sector_watchlists,
        "catalysts": catalysts.get("catalysts", []) if isinstance(catalysts, dict) else [],
        "universe_meta": universe_meta,
        "warnings": warnings,
        "errors": errors,
    }


def _should_merge_broad_universe(config: dict[str, Any], universe: str | None) -> bool:
    universe_config = config.get("universe", {}) if isinstance(config.get("universe"), dict) else {}
    if not bool(universe_config.get("include_existing_broad_universe", True)):
        return False
    mode = str(universe or universe_config.get("primary") or "market").lower()
    return mode in {"market", "all", "sp500_plus_emerging"}


def merge_broad_universe(core_rows_in: list[dict[str, Any]], config: dict[str, Any], warnings: list[str]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    inputs = config.get("input_files", {}) if isinstance(config.get("input_files"), dict) else {}
    existing = {normalize_ticker(row.get("ticker")): dict(row) for row in core_rows_in if normalize_ticker(row.get("ticker"))}
    seed_rows = _load_seed_rows(inputs, config)
    cache_dir = resolve_path(inputs.get("provider_cache_dir") or config.get("provider_cache_dir") or "projects/alphahunter/output/nightly/provider_cache")
    sp500_tickers = _sp500_ticker_set(config)
    added = 0
    excluded: list[dict[str, Any]] = []
    for seed in seed_rows:
        ticker = normalize_ticker(seed.get("ticker"))
        if not ticker or ticker in existing:
            continue
        provider_data, cache_path = load_provider_cache(ticker, cache_dir)
        history = provider_data.get("price_history", []) if isinstance(provider_data.get("price_history"), list) else []
        latest_price = _num(provider_data.get("latest_price")) or _latest_close(history)
        market_cap = _num(provider_data.get("market_cap"))
        dollar_volume = average_dollar_volume(history, 20)
        reasons = evaluate_emerging_eligibility(
            latest_price=latest_price,
            market_cap=market_cap,
            price_history_days=len(history),
            average_dollar_volume_20d=dollar_volume,
            market_data_present=bool(cache_path) and bool(history or latest_price is not None),
            config=config,
        )
        if provider_data.get("stale"):
            reasons = list(reasons) + ["stale_provider_data"]
        if reasons:
            excluded.append({"ticker": ticker, "exclusion_reasons": reasons, "source": seed.get("source") or "broad_universe_seed"})
            continue
        existing[ticker] = {
            "ticker": ticker,
            "company_name": provider_data.get("company_name") or seed.get("company_name") or ticker,
            "sector": provider_data.get("sector") or seed.get("sector") or "Unknown",
            "industry": provider_data.get("industry") or "",
            "sp500_member": ticker in sp500_tickers,
            "latest_price": latest_price,
            "market_cap": market_cap,
            "core_watchlist_score": _emerging_rank_score(latest_price, history, dollar_volume, market_cap),
            "emerging_rank_score": _emerging_rank_score(latest_price, history, dollar_volume, market_cap),
            "quality_score": 50.0,
            "data_reliability_score": 70.0 if history else 40.0,
            "source": seed.get("source") or "broad_universe_seed",
            "source_paths": {"provider_cache": cache_path} if cache_path else {},
            "median_dollar_volume_63d": dollar_volume,
            "price_history_days": len(history),
        }
        added += 1
    if not seed_rows:
        warnings.append("Broad universe seed files were empty or missing; emerging market universe used S&P/core rows only.")
    return list(existing.values()), {
        "broad_universe_merged": True,
        "broad_universe_seed_count": len(seed_rows),
        "broad_universe_added": added,
        "broad_universe_excluded": excluded,
    }


def _sp500_ticker_set(config: dict[str, Any]) -> set[str]:
    try:
        from ..core_watchlist.sp500_constituents import load_sp500_constituents

        constituents, _meta = load_sp500_constituents(config)
        return {normalize_ticker(item.ticker) for item in constituents if normalize_ticker(item.ticker)}
    except Exception:
        return set()


def _load_seed_rows(inputs: dict[str, Any], config: dict[str, Any]) -> list[dict[str, Any]]:
    paths = [
        inputs.get("universe_seed_csv") or config.get("universe_seed_csv") or "projects/alphahunter/nightly/config/universe_seed.csv",
        inputs.get("expanded_universe_seed_csv") or config.get("expanded_universe_seed_csv") or "projects/alphahunter/nightly/config/expanded_universe_seed.csv",
    ]
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    for path_value in paths:
        path = resolve_path(path_value)
        if not path.exists():
            continue
        with path.open("r", encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                ticker = normalize_ticker(row.get("ticker"))
                if not ticker or ticker in seen:
                    continue
                seen.add(ticker)
                rows.append(
                    {
                        "ticker": ticker,
                        "company_name": row.get("name_optional") or row.get("company_name") or ticker,
                        "source": row.get("source") or path.name,
                        "notes": row.get("notes") or "",
                    }
                )
    return rows


def _emerging_rank_score(latest_price: float | None, history: list[dict[str, Any]], dollar_volume: float | None, market_cap: float | None) -> float:
    score = 20.0
    if dollar_volume:
        score += min(35.0, max(0.0, (float(dollar_volume) / 50_000_000.0) * 10.0))
    if history and len(history) >= 60:
        start = _latest_close(history[:-20] or history)
        end = latest_price or _latest_close(history)
        if start and end and start > 0:
            ret = ((end - start) / start) * 100.0
            score += max(-15.0, min(25.0, ret))
        score += min(15.0, len(history) / 50.0)
    if market_cap:
        # Emerging rank should not prefer the largest remaining companies.
        cap = float(market_cap)
        if 500_000_000 <= cap <= 20_000_000_000:
            score += 6.0
        elif cap <= 50_000_000_000:
            score += 2.0
    return round(max(0.0, min(100.0, score)), 2)


def _latest_close(price_history: list[dict[str, Any]]) -> float | None:
    if not price_history:
        return None
    row = sorted(price_history, key=lambda item: str(item.get("date", "")))[-1]
    return _num(row.get("adjusted_close") if row.get("adjusted_close") is not None else row.get("close"))


def core_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for key in ("selected", "records"):
        values = payload.get(key, []) if isinstance(payload, dict) else []
        if isinstance(values, list):
            rows.extend(item for item in values if isinstance(item, dict))
    unique: dict[str, dict[str, Any]] = {}
    for row in rows:
        ticker = str(row.get("ticker") or "").upper()
        if not ticker:
            continue
        previous = unique.get(ticker, {})
        if (_num(row.get("core_watchlist_score")) or 0) >= (_num(previous.get("core_watchlist_score")) or -1):
            unique[ticker] = row
    return list(unique.values())


def by_ticker(rows: Any) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    if not isinstance(rows, list):
        return result
    for row in rows:
        if not isinstance(row, dict):
            continue
        ticker = str(row.get("ticker") or "").upper()
        if ticker:
            result[ticker] = row
    return result


def freshness_by_ticker(payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    if not isinstance(payload, dict):
        return {}
    rows = payload.get("candidate_freshness") or payload.get("freshness") or payload.get("items") or []
    return by_ticker(rows)


def price_history_from_core(row: dict[str, Any]) -> list[dict[str, Any]]:
    ticker = str(row.get("ticker") or "").upper()
    path_text = str((row.get("source_paths") or {}).get("provider_cache") or "")
    cache_dir = str(Path(path_text).parent) if path_text else None
    data, _path = load_provider_cache(ticker, cache_dir)
    history = data.get("price_history") if isinstance(data.get("price_history"), list) else []
    if history:
        return sorted([item for item in history if isinstance(item, dict)], key=lambda item: str(item.get("date", "")))
    if not path_text:
        return []
    path = resolve_path(path_text)
    if not path.exists():
        return []
    payload = _load_json(path, [], [])
    data = payload.get("data", payload) if isinstance(payload, dict) else {}
    history = data.get("price_history", []) if isinstance(data, dict) else []
    if not isinstance(history, list):
        return []
    return sorted([item for item in history if isinstance(item, dict)], key=lambda item: str(item.get("date", "")))


def window_return(history: list[dict[str, Any]], days: int) -> float | None:
    if len(history) <= days:
        return None
    start = price(history[-days - 1])
    end = price(history[-1])
    if start is None or end is None or start <= 0:
        return None
    return ((end - start) / start) * 100.0


def price(row: dict[str, Any]) -> float | None:
    return _num(row.get("adjusted_close") if row.get("adjusted_close") is not None else row.get("close"))


def number(value: Any) -> float | None:
    return _num(value)


def _load_json(path_value: str | Path | None, warnings: list[str], errors: list[str]) -> dict[str, Any]:
    if not path_value:
        return {}
    path = resolve_path(path_value)
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        warnings.append(f"missing local output: {path}")
    except Exception as exc:
        errors.append(f"could not load {path}: {type(exc).__name__}")
    return {}


def _num(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None
