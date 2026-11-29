"""Local-only OHLCV loader for research plan price levels."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import resolve_path
from .research_plan_types import PriceHistoryBundle


DATE_ALIASES = ("date", "timestamp", "datetime", "Date")
OPEN_ALIASES = ("open", "Open")
HIGH_ALIASES = ("high", "High")
LOW_ALIASES = ("low", "Low")
CLOSE_ALIASES = ("adjusted_close", "adj_close", "close", "Close")
RAW_CLOSE_ALIASES = ("close", "Close")
VOLUME_ALIASES = ("volume", "Volume")


def load_price_history_bundle(ticker: str, candidate: dict[str, Any], config: dict[str, Any]) -> PriceHistoryBundle:
    ticker = ticker.upper()
    price_config = config.get("price_levels", {})
    minimum = int(price_config.get("minimum_price_history_days", 120))
    use_adjusted = bool(price_config.get("use_adjusted_close", True))
    fallback_to_close = bool(price_config.get("fallback_to_close", True))
    history, source = discover_local_price_history(ticker, candidate, config)
    bundle = PriceHistoryBundle(
        ticker=ticker,
        company_name=str(candidate.get("company_name") or candidate.get("name") or ""),
        close_source=source,
    )
    if not history:
        bundle.errors.append("Insufficient local OHLCV: no cached price history found.")
        return bundle
    records: list[dict[str, Any]] = []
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
        if not date or open_value is None or high is None or low is None or close is None or volume is None:
            continue
        records.append(
            {
                "date": str(date),
                "open": open_value,
                "high": high,
                "low": low,
                "close": close,
                "raw_close": raw_close,
                "adjusted_close": adjusted,
                "volume": volume,
            }
        )
        if adjusted is not None:
            bundle.adjusted_close_used = True
    records.sort(key=lambda item: item["date"])
    bundle.records = records
    bundle.price_history_days = len(records)
    if records:
        latest = records[-1]
        bundle.latest_price = _round(latest.get("close"), config)
        bundle.latest_date = str(latest.get("date") or "")
    if len(records) < minimum:
        bundle.errors.append(f"Insufficient local OHLCV: {len(records)} day(s), minimum {minimum}.")
        return bundle
    bundle.dataframe_ready = True
    bundle.is_fresh = _is_fresh(ticker, bundle.latest_date, config)
    if not bundle.is_fresh:
        bundle.warnings.append("Price freshness needs review.")
    return bundle


def discover_local_price_history(ticker: str, candidate: dict[str, Any], config: dict[str, Any]) -> tuple[list[dict[str, Any]], str]:
    for container in (candidate, _dict(candidate.get("signals")), _dict(candidate.get("data")), _dict(candidate.get("outcome_context"))):
        history = _extract_history(container)
        if history:
            return history, "candidate_record"
    for key in ("latest_report_json", "brain_v2_top_25_json", "top_25_json"):
        path_value = config.get("input_files", {}).get(key)
        if not path_value:
            continue
        payload = _load_json(resolve_path(path_value))
        for row in _candidate_rows(payload):
            if _ticker(row) == ticker:
                history = _extract_history(row) or _extract_history(_dict(row.get("signals"))) or _extract_history(_dict(row.get("data")))
                if history:
                    return history, key
    cached = _load_cached_price_history(ticker, config)
    if cached:
        return cached, "provider_cache"
    return [], "unavailable"


def _load_cached_price_history(ticker: str, config: dict[str, Any]) -> list[dict[str, Any]]:
    cache_dir = resolve_path(config.get("input_files", {}).get("provider_cache_dir", "projects/alphahunter/output/nightly/provider_cache"))
    if not cache_dir.exists():
        return []
    patterns = [f"*_{ticker}_*.json", f"{ticker}_*.json"]
    candidates: list[Path] = []
    for pattern in patterns:
        candidates.extend(sorted(cache_dir.glob(pattern)))
    for path in candidates:
        payload = _load_json(path)
        if _payload_ticker(payload) not in {"", ticker}:
            continue
        history = _extract_history(payload) or _extract_history(_dict(payload.get("data")))
        if history:
            return history
    return []


def _is_fresh(ticker: str, latest_date: str | None, config: dict[str, Any]) -> bool:
    freshness = _freshness_row(ticker, config)
    if freshness:
        if freshness.get("price_stale") or freshness.get("stale_critical_data"):
            return False
        return True
    if not latest_date:
        return False
    try:
        parsed = datetime.fromisoformat(str(latest_date)[:10]).replace(tzinfo=timezone.utc)
    except ValueError:
        return False
    age_hours = (datetime.now(timezone.utc) - parsed).total_seconds() / 3600
    return age_hours <= float(config.get("price_levels", {}).get("max_price_age_hours", 24))


def _freshness_row(ticker: str, config: dict[str, Any]) -> dict[str, Any]:
    path_value = config.get("input_files", {}).get("freshness_json")
    if not path_value:
        return {}
    payload = _load_json(resolve_path(path_value))
    rows = payload.get("candidate_freshness", []) if isinstance(payload, dict) else []
    for row in rows if isinstance(rows, list) else []:
        if isinstance(row, dict) and _ticker(row) == ticker:
            return row
    return {}


def _extract_history(value: dict[str, Any]) -> list[dict[str, Any]]:
    for key in ("price_history", "historical", "prices", "daily_prices", "ohlcv"):
        rows = value.get(key)
        if isinstance(rows, list):
            return [row for row in rows if isinstance(row, dict)]
    return []


def _candidate_rows(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [row for row in payload if isinstance(row, dict)]
    if isinstance(payload, dict):
        for key in ("signals", "top_25", "candidates", "items"):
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


def _payload_ticker(payload: Any) -> str:
    if not isinstance(payload, dict):
        return ""
    return _ticker(payload) or _ticker(_dict(payload.get("data")))


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _float(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _round(value: Any, config: dict[str, Any]) -> float | None:
    number = _float(value)
    if number is None:
        return None
    return round(number, int(config.get("price_levels", {}).get("round_price_decimals", 2)))

