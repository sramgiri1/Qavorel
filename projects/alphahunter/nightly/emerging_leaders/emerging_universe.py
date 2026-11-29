"""Local universe loading for Emerging Leaders."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import resolve_path


def load_emerging_context(config: dict[str, Any]) -> dict[str, Any]:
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
    return {
        "core_payload": core,
        "core_rows": rows,
        "plans_by_ticker": by_ticker(plans.get("cards", []) if isinstance(plans, dict) else []),
        "technical_by_ticker": by_ticker(technical.get("composites", []) if isinstance(technical, dict) else []),
        "signals_by_ticker": by_ticker(signals.get("signals", []) if isinstance(signals, dict) else []),
        "freshness_by_ticker": freshness_by_ticker(freshness),
        "sector_watchlists": sector_watchlists,
        "catalysts": catalysts.get("catalysts", []) if isinstance(catalysts, dict) else [],
        "warnings": warnings,
        "errors": errors,
    }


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
    rows = payload.get("freshness", payload.get("items", [])) if isinstance(payload, dict) else []
    return by_ticker(rows)


def price_history_from_core(row: dict[str, Any]) -> list[dict[str, Any]]:
    path_text = str((row.get("source_paths") or {}).get("provider_cache") or "")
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
