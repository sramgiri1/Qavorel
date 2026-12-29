"""Build the Core 50 S&P 500 liquidity watchlist from local/cache data."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import resolve_path
from .core_watchlist_types import CoreWatchlistRecord, SP500Constituent
from .eligibility import average_dollar_volume, evaluate_core_eligibility, evaluate_emerging_eligibility
from .provider_cache_loader import load_provider_cache
from .liquidity_scoring import score_liquidity
from .quality_scoring import score_quality
from .sector_balancer import balance_sectors
from .sp500_constituents import load_sp500_constituents
from .technical_volume_scoring import score_technical_volume
from .track_record_scoring import score_track_record
from .turnover_control import apply_turnover_control, write_turnover_outputs
from .watchlist_controls import apply_watchlist_controls, load_watchlist_controls, normalize_ticker
from projects.alphahunter.nightly.ranking import score_rank_key


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def build_core_watchlist(config: dict[str, Any], *, target_count: int | None = None) -> dict[str, Any]:
    generated_at = utc_now()
    constituents, source_meta = load_sp500_constituents(config)
    controls = load_watchlist_controls(config)
    allowed_tickers, control_rejections = apply_watchlist_controls([item.ticker for item in constituents], controls)
    constituent_by_ticker = {normalize_ticker(item.ticker): item for item in constituents}
    for ticker in allowed_tickers:
        if ticker not in constituent_by_ticker:
            include_row = (controls.get("manual_include") or {}).get(ticker, {})
            constituent_by_ticker[ticker] = SP500Constituent(
                ticker=ticker,
                company_name=include_row.get("name_optional") or include_row.get("company_name") or ticker,
                sector="Unknown",
                industry="",
                source="custom_watchlist" if ticker in set(controls.get("watchlist") or []) else "manual_include",
            )
    constituents = [constituent_by_ticker[ticker] for ticker in allowed_tickers if ticker in constituent_by_ticker]
    technical = _load_json(config.get("input_files", {}).get("technical_signals_json"))
    records: list[CoreWatchlistRecord] = []
    excluded_records: list[dict[str, Any]] = []
    warnings: list[str] = []
    if source_meta.get("warning"):
        warnings.append(source_meta["warning"])
    for rejection in control_rejections:
        excluded_records.append({"ticker": rejection["ticker"], "eligible": False, "exclusion_reasons": [rejection["reason"]], "selected": False})
    for constituent in constituents:
        provider_data, cache_path = _load_provider_cache(constituent.ticker, config)
        price_history = provider_data.get("price_history", []) if isinstance(provider_data.get("price_history"), list) else []
        liquidity = score_liquidity(price_history, config)
        track = score_track_record(price_history, config)
        quality = score_quality(provider_data, config)
        technical_volume = score_technical_volume(constituent.ticker, technical, liquidity)
        latest_price = _float(provider_data.get("latest_price")) or _latest_close(price_history)
        market_cap = _float(provider_data.get("market_cap"))
        data_reliability = _data_reliability(provider_data, price_history, liquidity, track, quality)
        weights = config.get("scoring_weights", {}) if isinstance(config.get("scoring_weights"), dict) else {}
        composite = (
            liquidity.score * float(weights.get("liquidity", 30))
            + track.score * float(weights.get("track_record", 25))
            + quality.score * float(weights.get("quality", 20))
            + technical_volume.score * float(weights.get("technical_volume_action", 15))
            + data_reliability * float(weights.get("data_reliability", 10))
        ) / max(1.0, sum(float(value) for value in weights.values()) if weights else 100.0)
        record_warnings = []
        market_data_present = bool(cache_path) and bool(price_history or latest_price is not None or market_cap is not None)
        if not cache_path:
            record_warnings.append("missing local provider cache")
        if provider_data.get("stale"):
            record_warnings.append("stale_provider_data")
        is_sp500 = constituent.source not in {"manual_include", "custom_watchlist"}
        if is_sp500:
            exclusion_reasons = evaluate_core_eligibility(
                latest_price=latest_price,
                market_cap=market_cap,
                price_history_days=len(price_history),
                median_dollar_volume_63d=liquidity.median_dollar_volume_63d,
                median_dollar_volume_252d=liquidity.median_dollar_volume_252d,
                average_volume_63d=liquidity.average_volume_63d,
                market_data_present=market_data_present,
                config=config,
            )
        else:
            exclusion_reasons = evaluate_emerging_eligibility(
                latest_price=latest_price,
                market_cap=market_cap,
                price_history_days=len(price_history),
                average_dollar_volume_20d=average_dollar_volume(price_history, 20),
                market_data_present=market_data_present,
                config={"universe": {"minimum_price": 3, "minimum_market_cap": 500_000_000, "minimum_price_history_days": 60, "minimum_average_dollar_volume_20d": 10_000_000}},
            )
        if market_cap is None and market_data_present:
            record_warnings.append("market_cap_unavailable")
        if provider_data.get("stale"):
            exclusion_reasons = list(exclusion_reasons) + ["stale_provider_data"]
        if exclusion_reasons:
            record_warnings.extend(exclusion_reasons)
        elif is_sp500 and len(price_history) < int(config.get("eligibility", {}).get("minimum_price_history_days", 756)):
            record_warnings.append("local price history below configured minimum")
        record_warnings.extend(liquidity.warnings + track.warnings + quality.warnings + technical_volume.warnings)
        record = CoreWatchlistRecord(
            ticker=constituent.ticker,
            company_name=provider_data.get("company_name") or constituent.company_name,
            sector=_normalize_sector(provider_data.get("sector") or constituent.sector),
            industry=provider_data.get("industry") or constituent.industry,
            sp500_member=constituent.source not in {"manual_include", "custom_watchlist"},
            sp500_source=constituent.source,
            market_cap=market_cap,
            latest_price=latest_price,
            median_dollar_volume_63d=liquidity.median_dollar_volume_63d,
            median_dollar_volume_252d=liquidity.median_dollar_volume_252d,
            average_volume_63d=liquidity.average_volume_63d,
            liquidity_score=liquidity.score,
            track_record_score=track.score,
            quality_score=quality.score,
            technical_volume_score=technical_volume.score,
            data_reliability_score=data_reliability,
            core_watchlist_score=round(max(0.0, min(100.0, composite)), 2),
            warnings=sorted(set(record_warnings)),
            source_paths={"provider_cache": cache_path} if cache_path else {},
            eligible=not exclusion_reasons,
            exclusion_reasons=exclusion_reasons,
            price_history_days=len(price_history),
        )
        if exclusion_reasons:
            excluded_records.append(record.to_dict())
            continue
        records.append(record)
    records.sort(key=lambda row: score_rank_key(row.core_watchlist_score, row.ticker))
    for rank, record in enumerate(records, start=1):
        record.overall_rank = rank
    _assign_sector_ranks(records)
    config = {**config, "target_count": target_count or config.get("target_count", 50)}
    balanced = balance_sectors(records, config)
    selected_tickers, turnover = apply_turnover_control(records, balanced.selected_tickers, config)
    selected_set = set(selected_tickers)
    for record in records:
        record.selected = record.ticker in selected_set
    selected = [record for record in records if record.selected]
    turnover_paths = write_turnover_outputs(turnover, config)
    summary = _summary(config, generated_at, records, selected, balanced, turnover, warnings, excluded_records)
    payload = {
        "generated_at": generated_at,
        "watchlist_name": config.get("watchlist_name", "Core 50 S&P 500 Liquidity Watchlist"),
        "constituent_source": source_meta,
        "watchlist_controls": {
            "watchlist": controls.get("watchlist", []),
            "watchlist_restricted": controls.get("watchlist_restricted", False),
            "excluded_tickers": controls.get("excluded_tickers", []),
            "manual_include": sorted((controls.get("manual_include") or {}).keys()),
        },
        "records": [record.to_dict() for record in records],
        "selected": [record.to_dict() for record in selected],
        "excluded": excluded_records,
        "sector_balance": balanced.to_dict(),
        "turnover": turnover,
        "summary": summary,
        "provider_calls_made": 0,
        "fmp_calls_made": 0,
        "local_only_mode": True,
    }
    payload["_turnover_paths"] = turnover_paths
    return payload


def _summary(config: dict[str, Any], generated_at: str, records: list[CoreWatchlistRecord], selected: list[CoreWatchlistRecord], balanced: Any, turnover: dict[str, Any], warnings: list[str], excluded_records: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    excluded_records = excluded_records or []
    sectors = {record.sector for record in selected}
    return {
        "generated_at": generated_at,
        "core_watchlist_system_name": config.get("core_watchlist_system_name", "alphahunter_m19g_core_50_sp500_liquidity_watchlist"),
        "enabled": True,
        "mode": config.get("mode", "cache_first"),
        "provider_calls_made": 0,
        "fmp_calls_made": 0,
        "local_only_mode": True,
        "candidates_considered": len(records) + len(excluded_records),
        "eligible_count": len(records),
        "excluded_count": len(excluded_records),
        "selected_count": len(selected),
        "target_count": config.get("target_count", 50),
        "sector_coverage_count": len(sectors),
        "sector_counts": {sector: sum(1 for record in selected if record.sector == sector) for sector in sorted(sectors)},
        "top_core_score": selected[0].core_watchlist_score if selected else None,
        "top_liquidity": [record.ticker for record in sorted(selected, key=lambda row: score_rank_key(row.liquidity_score, row.ticker))[:5]],
        "top_track_record": [record.ticker for record in sorted(selected, key=lambda row: score_rank_key(row.track_record_score, row.ticker))[:5]],
        "heavy_volume_action": [record.ticker for record in sorted(selected, key=lambda row: score_rank_key(row.technical_volume_score, row.ticker))[:5]],
        "additions": turnover.get("additions", []),
        "removals": turnover.get("removals", []),
        "review_for_removal": turnover.get("review_for_removal", []),
        "rejected_due_to_sector_cap": balanced.rejected_due_to_sector_cap,
        "warning_count": len(warnings) + sum(len(record.warnings) for record in records),
        "warnings": warnings,
        "errors": [],
    }


def _load_provider_cache(ticker: str, config: dict[str, Any]) -> tuple[dict[str, Any], str]:
    cache_dir = config.get("input_files", {}).get("provider_cache_dir", "projects/alphahunter/output/nightly/provider_cache")
    return load_provider_cache(ticker, cache_dir)


def _load_json(path_value: str | None) -> dict[str, Any]:
    if not path_value:
        return {}
    path = resolve_path(path_value)
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def _data_reliability(provider_data: dict[str, Any], price_history: list[dict[str, Any]], liquidity: Any, track: Any, quality: Any) -> float:
    score = 30.0 if provider_data else 0.0
    score += min(35.0, len(price_history) / 252 * 20.0)
    score += 15.0 if not liquidity.warnings else 7.0
    score += 10.0 if not track.warnings else 4.0
    score += 10.0 if not quality.warnings else 4.0
    return round(max(0.0, min(100.0, score)), 2)


def _assign_sector_ranks(records: list[CoreWatchlistRecord]) -> None:
    sectors = sorted({record.sector for record in records})
    for sector in sectors:
        sector_rows = [record for record in records if record.sector == sector]
        for rank, record in enumerate(sorted(sector_rows, key=lambda row: score_rank_key(row.core_watchlist_score, row.ticker)), start=1):
            record.sector_rank = rank


def _normalize_sector(sector: Any) -> str:
    text = str(sector or "Unknown")
    mapping = {
        "Technology": "Information Technology",
        "Financial Services": "Financials",
        "Consumer Cyclical": "Consumer Discretionary",
        "Consumer Defensive": "Consumer Staples",
        "Healthcare": "Health Care",
        "Communication Services": "Communication Services",
        "Industrials": "Industrials",
        "Energy": "Energy",
        "Utilities": "Utilities",
        "Real Estate": "Real Estate",
        "Basic Materials": "Materials",
    }
    return mapping.get(text, text)


def _latest_close(price_history: list[dict[str, Any]]) -> float | None:
    if not price_history:
        return None
    row = sorted(price_history, key=lambda item: str(item.get("date", "")))[-1]
    return _float(row.get("adjusted_close") if row.get("adjusted_close") is not None else row.get("close"))


def _float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
