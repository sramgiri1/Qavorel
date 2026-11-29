"""Persist daily technical signal events without provider calls."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import resolve_path
from ..technical_indicators.ohlcv_adapter import discover_local_price_history
from .technical_performance_types import TechnicalSignalEvent


def load_event_store(config: dict[str, Any]) -> list[dict[str, Any]]:
    path = _event_store_path(config)
    if not path.exists():
        return []
    payload = _load_json(path)
    rows = payload.get("events", []) if isinstance(payload, dict) else payload if isinstance(payload, list) else []
    return [row for row in rows if isinstance(row, dict)]


def update_event_store(config: dict[str, Any], generated_at: str | None = None) -> dict[str, Any]:
    generated_at = generated_at or _utc_now()
    technical = _load_json(resolve_path(config.get("input_files", {}).get("technical_signals_json", ""))) or {}
    composites = technical.get("composites", []) if isinstance(technical, dict) else []
    signals = technical.get("signals", []) if isinstance(technical, dict) else []
    if not isinstance(composites, list):
        composites = []
    if not isinstance(signals, list):
        signals = []
    warnings: list[str] = []
    if not composites:
        warnings.append("missing technical composite records; no technical events added")
    directional_by_ticker = _by_ticker(_load_rows(config, "directional_signals_json", "signals"))
    alignment_by_ticker = _by_ticker(_load_rows(config, "technical_directional_alignment_json", "alignments"))
    brain_by_ticker = _by_ticker(_load_rows(config, "brain_v2_top_25_json", None))
    sector_by_ticker = _sector_by_ticker(_load_json(resolve_path(config.get("input_files", {}).get("sector_watchlists_json", ""))))
    signal_by_ticker = _by_ticker(signals)
    existing = load_event_store(config)
    existing_by_id = {str(row.get("event_id")): row for row in existing if row.get("event_id")}
    event_date = _date_from_generated_at(generated_at or technical.get("generated_at"))
    new_events: list[dict[str, Any]] = []
    for composite in composites:
        if not isinstance(composite, dict):
            continue
        ticker = _ticker(composite)
        if not ticker:
            continue
        event_id = f"{event_date}:{ticker}"
        if config.get("tracking", {}).get("deduplicate_same_ticker_same_day", True) and event_id in existing_by_id:
            continue
        directional = directional_by_ticker.get(ticker, {})
        alignment = alignment_by_ticker.get(ticker, {})
        brain = brain_by_ticker.get(ticker, {})
        sector = sector_by_ticker.get(ticker, {})
        tech_signal = signal_by_ticker.get(ticker, {})
        price, price_date = _event_price(ticker, brain or composite, config)
        event = TechnicalSignalEvent(
            event_id=event_id,
            ticker=ticker,
            company_name=str(composite.get("company_name") or directional.get("company_name") or brain.get("company_name") or ""),
            event_date=event_date,
            generated_at=generated_at,
            directional_signal=directional.get("signal") or alignment.get("directional_signal"),
            technical_label=composite.get("technical_confirmation_label"),
            technical_subtype=composite.get("technical_confirmation_subtype"),
            technical_composite_score=_float(composite.get("technical_composite_score")),
            trend_score=_float(composite.get("trend_score")),
            momentum_score=_float(composite.get("momentum_score")),
            volume_confirmation_score=_float(composite.get("volume_confirmation_score")),
            volatility_risk_score=_float(composite.get("volatility_risk_score")),
            technical_risks=[str(item) for item in _list(composite.get("top_negative_technical_factors") or tech_signal.get("technical_risks"))],
            technical_conflicts=[str(item) for item in _list(composite.get("technical_conflicts"))],
            indicator_flags=_indicator_flags(tech_signal),
            alignment_category=alignment.get("alignment_category"),
            brain_v2_score=_float(directional.get("brain_v2_score") or brain.get("brain_v2_score") or brain.get("score")),
            confidence=_float(directional.get("confidence") or brain.get("confidence")),
            data_quality=_float(directional.get("data_quality") or brain.get("data_quality")),
            sector_group=sector.get("sector_group"),
            price_at_event=price,
            price_date=price_date,
            source_paths={
                key: str(value)
                for key, value in config.get("input_files", {}).items()
                if isinstance(value, str) and key.endswith("_json")
            },
        ).to_dict()
        new_events.append(event)
        existing_by_id[event_id] = event
    events = sorted(existing_by_id.values(), key=lambda row: (str(row.get("event_date", "")), str(row.get("ticker", ""))))
    path = _event_store_path(config)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": generated_at,
        "provider_calls_made": 0,
        "fmp_calls_made": 0,
        "local_only_mode": True,
        "events": events,
    }
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return {
        "events": events,
        "events_added": len(new_events),
        "event_store_path": str(path),
        "warnings": warnings,
    }


def _event_price(ticker: str, candidate: dict[str, Any], config: dict[str, Any]) -> tuple[float | None, str | None]:
    history, _source = discover_local_price_history(ticker, candidate, config)
    if not history:
        return None, None
    normalized = [row for row in history if isinstance(row, dict) and _price(row) is not None and _date(row)]
    if not normalized:
        return None, None
    normalized.sort(key=lambda row: str(_date(row)))
    last = normalized[-1]
    return _price(last), str(_date(last))


def _load_rows(config: dict[str, Any], input_key: str, list_key: str | None) -> list[dict[str, Any]]:
    path_value = config.get("input_files", {}).get(input_key)
    if not path_value:
        return []
    payload = _load_json(resolve_path(path_value))
    if list_key is None:
        rows = payload if isinstance(payload, list) else []
    else:
        rows = payload.get(list_key, []) if isinstance(payload, dict) else []
    return [row for row in rows if isinstance(row, dict)]


def _sector_by_ticker(payload: Any) -> dict[str, dict[str, Any]]:
    rows = payload.get("items", []) if isinstance(payload, dict) else []
    return _by_ticker(rows)


def _by_ticker(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {_ticker(row): row for row in rows if _ticker(row)}


def _indicator_flags(technical_signal: dict[str, Any]) -> list[str]:
    flags: list[str] = []
    for key in ["trend_signals", "momentum_signals", "volume_signals", "volatility_signals"]:
        for value in _list(technical_signal.get(key)):
            text = str(value)
            if ":" in text:
                continue
            flags.append(text)
    return list(dict.fromkeys(flags))


def _event_store_path(config: dict[str, Any]) -> Path:
    return resolve_path(config.get("output", {}).get("technical_event_store_json", "projects/alphahunter/output/nightly/technical_performance/technical_signal_events.json"))


def _load_json(path: Path) -> Any:
    if not path or not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _ticker(row: dict[str, Any]) -> str:
    return str(row.get("ticker") or row.get("symbol") or "").strip().upper()


def _date(row: dict[str, Any]) -> Any:
    return row.get("date") or row.get("timestamp") or row.get("datetime") or row.get("Date")


def _price(row: dict[str, Any]) -> float | None:
    return _float(row.get("adjusted_close") or row.get("adj_close") or row.get("close") or row.get("Close"))


def _date_from_generated_at(value: Any) -> str:
    text = str(value or "")
    if len(text) >= 10:
        return text[:10]
    return datetime.now(timezone.utc).date().isoformat()


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _float(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []
