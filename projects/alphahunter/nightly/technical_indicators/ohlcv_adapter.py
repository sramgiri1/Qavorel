"""Local-only OHLCV discovery and normalization for `ta`."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from ..config import resolve_path
from .technical_types import OHLCVBundle, OHLCVRecord


DATE_ALIASES = ("date", "timestamp", "datetime", "Date")
OPEN_ALIASES = ("open", "Open")
HIGH_ALIASES = ("high", "High")
LOW_ALIASES = ("low", "Low")
CLOSE_ALIASES = ("adjusted_close", "adj_close", "close", "Close")
RAW_CLOSE_ALIASES = ("close", "Close")
VOLUME_ALIASES = ("volume", "Volume")


def load_candidate_records(config: dict[str, Any]) -> list[dict[str, Any]]:
    inputs = config.get("input_files", {})
    merged: list[dict[str, Any]] = []
    seen: set[str] = set()
    for key in ("analysis_universe_json", "core_watchlist_json", "brain_v2_top_25_json", "top_25_json", "latest_report_json"):
        path_value = inputs.get(key)
        if not path_value:
            continue
        payload = _load_json(resolve_path(path_value))
        rows = _candidate_rows(payload)
        for row in rows:
            ticker = _ticker(row)
            if not ticker or ticker in seen:
                continue
            seen.add(ticker)
            merged.append(row)
        if key == "analysis_universe_json" and merged:
            return merged
    return merged


def discover_local_price_history(ticker: str, candidate: dict[str, Any], config: dict[str, Any]) -> tuple[list[dict[str, Any]], str]:
    for container in (candidate, _dict(candidate.get("signals")), _dict(candidate.get("data"))):
        history = _extract_history(container)
        if history:
            return history, "candidate_record"
    latest_report = _load_json(resolve_path(config.get("input_files", {}).get("latest_report_json", ""))) if config.get("input_files", {}).get("latest_report_json") else None
    for row in _candidate_rows(latest_report):
        if _ticker(row) == ticker:
            history = _extract_history(row) or _extract_history(_dict(row.get("signals")))
            if history:
                return history, "latest_report_json"
    cached = _load_cached_price_history(ticker, config)
    if cached:
        return cached, "provider_cache"
    return [], "unavailable"


def build_ohlcv_bundle(ticker: str, candidate: dict[str, Any], config: dict[str, Any]) -> tuple[OHLCVBundle, pd.DataFrame | None]:
    price_config = config.get("price_history", {})
    minimum = int(price_config.get("minimum_days_required", 120))
    require_volume = bool(price_config.get("require_volume", True))
    use_adjusted = bool(price_config.get("use_adjusted_close", True))
    fallback_to_close = bool(price_config.get("fallback_to_close", True))
    history, source = discover_local_price_history(ticker, candidate, config)
    bundle = OHLCVBundle(ticker=ticker, company_name=str(candidate.get("company_name") or candidate.get("name") or ""))
    bundle.close_source = source
    if not history:
        bundle.errors.append("insufficient local OHLCV: no cached price history found")
        return bundle, None
    records: list[OHLCVRecord] = []
    for row in history:
        if not isinstance(row, dict):
            continue
        date = _first(row, DATE_ALIASES)
        open_value = _float(_first(row, OPEN_ALIASES))
        high = _float(_first(row, HIGH_ALIASES))
        low = _float(_first(row, LOW_ALIASES))
        raw_close = _float(_first(row, RAW_CLOSE_ALIASES))
        adjusted = _float(row.get("adjusted_close") if use_adjusted else None)
        close = adjusted if adjusted is not None else raw_close if fallback_to_close else None
        volume = _float(_first(row, VOLUME_ALIASES))
        if not date or open_value is None or high is None or low is None or close is None:
            continue
        if require_volume and volume is None:
            continue
        records.append(
            OHLCVRecord(
                date=str(date),
                open=open_value,
                high=high,
                low=low,
                close=close,
                volume=volume or 0.0,
                raw_close=raw_close,
            )
        )
        if adjusted is not None:
            bundle.adjusted_close_used = True
    records.sort(key=lambda item: item.date)
    bundle.records = records
    bundle.price_history_days = len(records)
    if len(records) < minimum:
        bundle.errors.append(f"insufficient local OHLCV: {len(records)} day(s), minimum {minimum}")
        return bundle, None
    df = pd.DataFrame(
        [
            {
                "Date": record.date,
                "Open": record.open,
                "High": record.high,
                "Low": record.low,
                "Close": record.close,
                "Volume": record.volume,
            }
            for record in records
        ]
    )
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    df = df.dropna(subset=["Date", "Open", "High", "Low", "Close", "Volume"]).sort_values("Date")
    if len(df) < minimum:
        bundle.errors.append(f"insufficient local OHLCV after normalization: {len(df)} day(s), minimum {minimum}")
        return bundle, None
    bundle.price_history_days = len(df)
    bundle.dataframe_ready = True
    bundle.freshness_status = _freshness_status(ticker, config)
    return bundle, df


def _load_cached_price_history(ticker: str, config: dict[str, Any]) -> list[dict[str, Any]]:
    cache_dir = resolve_path(config.get("input_files", {}).get("provider_cache_dir", "projects/alphahunter/output/nightly/provider_cache"))
    if not cache_dir.exists():
        return []
    normalized = ticker.upper()
    patterns = [
        f"*_{normalized}_*.json",
        f"{normalized}_*.json",
        f"*{normalized}*.json",
    ]
    for pattern in patterns:
        for path in sorted(cache_dir.glob(pattern)):
            payload = _load_json(path)
            history = _extract_history(payload) or _extract_history(_dict(payload.get("data")))
            if history:
                return history
    return []


def _extract_history(value: dict[str, Any]) -> list[dict[str, Any]]:
    for key in ("price_history", "historical", "prices", "daily_prices", "ohlcv"):
        rows = value.get(key)
        if isinstance(rows, list):
            return [row for row in rows if isinstance(row, dict)]
    return []


def _freshness_status(ticker: str, config: dict[str, Any]) -> str:
    path_value = config.get("input_files", {}).get("freshness_json")
    if not path_value:
        return "unknown"
    payload = _load_json(resolve_path(path_value))
    rows = payload.get("candidate_freshness", []) if isinstance(payload, dict) else []
    for row in rows if isinstance(rows, list) else []:
        if isinstance(row, dict) and _ticker(row) == ticker:
            if row.get("stale_critical_data") or "price_stale" in row.get("stale_flags", []):
                return "stale"
            return "fresh"
    from ..daily_bar_freshness import daily_bar_is_fresh

    cached = _load_cached_price_history(ticker, config)
    if cached:
        latest = sorted(cached, key=lambda item: str(item.get("date") or ""))[-1]
        return "fresh" if daily_bar_is_fresh(latest.get("date")) else "stale"
    return "unknown"


def _candidate_rows(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [row for row in payload if isinstance(row, dict)]
    if isinstance(payload, dict):
        for key in ("top_25", "candidates", "selected", "records", "items", "signals"):
            rows = payload.get(key)
            if isinstance(rows, list):
                return [row for row in rows if isinstance(row, dict)]
    return []


def _load_json(path: Path) -> Any:
    if not path or not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _first(row: dict[str, Any], aliases: tuple[str, ...]) -> Any:
    for alias in aliases:
        if alias in row and row[alias] is not None:
            return row[alias]
    return None


def _ticker(row: dict[str, Any]) -> str:
    return str(row.get("ticker") or row.get("symbol") or "").strip().upper()


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _float(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None

