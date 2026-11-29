"""Build sector and catalyst watchlists from existing local outputs."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import resolve_path
from ..production_hygiene import filter_fixture_records
from .sector_catalyst_linker import catalysts_by_ticker, top_catalyst_summary
from .sector_mapper import SECTOR_GROUPS, load_sector_overrides, map_sector_group
from .sector_watchlist_types import SectorSummary, SectorWatchlistItem


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def build_sector_watchlists(config: dict[str, Any]) -> dict[str, Any]:
    warnings: list[str] = []
    inputs = config.get("input_files", {})
    brain = _read_json(inputs.get("brain_v2_top_25_json"), [], warnings, "brain_v2_top_25")
    top25 = _read_json(inputs.get("top_25_json"), [], warnings, "top_25")
    signals_payload = _read_json(inputs.get("directional_signals_json"), {}, warnings, "directional_signals")
    catalysts_payload = _read_json(inputs.get("news_catalysts_json"), {}, warnings, "news_catalysts")
    alerts_payload = _read_json(inputs.get("alerts_json"), {}, warnings, "alerts")
    review_payload = _read_json(inputs.get("review_queue_json"), [], warnings, "review_queue")
    diagnostics_payload = _read_json(inputs.get("candidate_diagnostics_json"), [], warnings, "candidate_diagnostics")
    freshness_payload = _read_json(inputs.get("freshness_summary_json"), {}, warnings, "freshness_summary")
    overrides = load_sector_overrides(inputs.get("sector_overrides_csv"))

    candidates = _candidate_index(brain if isinstance(brain, list) and brain else top25)
    _merge_candidate_context(candidates, top25)
    diagnostics = _by_ticker(diagnostics_payload)
    signals = _signals_by_ticker(signals_payload)
    catalysts = catalysts_by_ticker(catalysts_payload)
    alerts = _alerts_by_ticker(alerts_payload)
    review = _by_ticker(review_payload)
    stale_candidate_flags = _stale_flags_by_ticker(freshness_payload)

    items: list[SectorWatchlistItem] = []
    for ticker, candidate in candidates.items():
        diagnostic = diagnostics.get(ticker, {})
        signal = signals.get(ticker, {})
        ticker_catalysts = catalysts.get(ticker, [])
        raw_sector = str(candidate.get("sector") or diagnostic.get("sector") or "")
        industry = str(candidate.get("industry") or diagnostic.get("industry") or "")
        override = overrides.get(ticker, {})
        sector_group = map_sector_group(
            {
                **candidate,
                "ticker": ticker,
                "raw_sector": raw_sector,
                "industry": industry,
                "positive_drivers": signal.get("positive_drivers", []),
            },
            ticker_catalysts,
            overrides,
        )
        risk_flags = _list(candidate.get("risk_flags")) or _list(diagnostic.get("main_risk_flags"))
        stale_flags = stale_candidate_flags.get(ticker, [])
        item = SectorWatchlistItem(
            ticker=ticker,
            company_name=str(candidate.get("company_name") or candidate.get("name") or diagnostic.get("company_name") or ""),
            sector_group=sector_group,
            raw_sector=raw_sector,
            industry=industry,
            directional_signal=str(signal.get("signal") or "WATCH"),
            score=_number(signal.get("brain_v2_score") or candidate.get("brain_v2_score") or candidate.get("score")),
            confidence=_number(signal.get("confidence") or candidate.get("confidence")),
            data_quality=_number(signal.get("data_quality") or candidate.get("data_quality") or diagnostic.get("data_quality")),
            top_catalyst=top_catalyst_summary(ticker_catalysts),
            catalyst_count=len(ticker_catalysts),
            risk_flags=[str(flag) for flag in risk_flags],
            stale_flags=stale_flags,
            review_priority=_number(review.get(ticker, {}).get("priority_score")),
            reason=override.get("notes") or _reason(signal, ticker_catalysts, alerts.get(ticker, []), stale_flags),
        )
        items.append(item)

    item_dicts = [item.to_dict() for item in items]
    item_dicts, hygiene_warnings = filter_fixture_records(item_dicts, config=config, context="sector_watchlists")
    warnings.extend(warning["reason"] for warning in hygiene_warnings)
    summaries = _sector_summaries(item_dicts)
    generated_at = utc_now()
    return {
        "generated_at": generated_at,
        "sector_watchlist_name": config.get("sector_watchlist_name", "alphahunter_m16b_sector_catalyst_watchlists"),
        "enabled": True,
        "local_only_mode": True,
        "provider_calls_allowed": False,
        "provider_calls_made": 0,
        "fmp_calls_avoided": True,
        "items": item_dicts,
        "sectors": summaries,
        "summary": {
            "generated_at": generated_at,
            "sector_count": len([sector for sector in summaries if sector.get("candidate_count", 0) > 0]),
            "candidate_count": len(item_dicts),
            "catalyst_count": sum(item.get("catalyst_count", 0) for item in item_dicts),
            "stale_data_count": sum(1 for item in item_dicts if item.get("stale_flags")),
            "risk_count": sum(1 for item in item_dicts if item.get("risk_flags")),
            "other_unknown_count": sum(1 for item in item_dicts if item.get("sector_group") == "Other / Unknown"),
            "sector_overrides_applied": sum(1 for item in item_dicts if item.get("ticker") in overrides),
            "top_sectors": [sector["sector_group"] for sector in summaries if sector.get("candidate_count", 0) > 0][:5],
            "warnings": warnings,
            "errors": [],
        },
        "warnings": warnings,
        "errors": [],
    }


def _sector_summaries(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    output: list[dict[str, Any]] = []
    for group in SECTOR_GROUPS:
        rows = [item for item in items if item.get("sector_group") == group]
        rows.sort(key=lambda item: (_signal_rank(item.get("directional_signal")), -(item.get("score") or 0)))
        if not rows:
            output.append(SectorSummary(sector_group=group).to_dict())
            continue
        counts = {signal: sum(1 for item in rows if item.get("directional_signal") == signal) for signal in ["STRONG_BUY", "BUY", "WATCH", "NEEDS_REVIEW", "SELL_REVIEW", "AVOID"]}
        high_risk = sorted(rows, key=lambda item: len(item.get("risk_flags", [])), reverse=True)[0]
        top_catalyst = next((item.get("top_catalyst") for item in rows if item.get("top_catalyst")), "")
        output.append(
            SectorSummary(
                sector_group=group,
                candidate_count=len(rows),
                strong_buy_count=counts["STRONG_BUY"],
                buy_count=counts["BUY"],
                watch_count=counts["WATCH"],
                needs_review_count=counts["NEEDS_REVIEW"],
                sell_review_count=counts["SELL_REVIEW"],
                avoid_count=counts["AVOID"],
                catalyst_count=sum(item.get("catalyst_count", 0) for item in rows),
                risk_count=sum(1 for item in rows if item.get("risk_flags")),
                stale_data_count=sum(1 for item in rows if item.get("stale_flags")),
                top_candidate=str(rows[0].get("ticker") or ""),
                highest_risk_candidate=str(high_risk.get("ticker") or ""),
                top_catalyst_summary=str(top_catalyst or ""),
                items=rows,
            ).to_dict()
        )
    return output


def _reason(signal: dict[str, Any], catalysts: list[dict[str, Any]], alerts: list[dict[str, Any]], stale_flags: list[str]) -> str:
    if catalysts:
        return f"{len(catalysts)} catalyst item(s) linked to current candidate context"
    if alerts:
        return f"{len(alerts)} alert item(s) linked to current candidate context"
    if stale_flags:
        return "Review data freshness before relying on this candidate"
    if signal.get("signal"):
        return f"Directional signal context: {signal.get('signal')}"
    return "Current Top 25 sector review candidate"


def _read_json(path_value: Any, default: Any, warnings: list[str], label: str) -> Any:
    if not path_value:
        return default
    path = resolve_path(path_value)
    if not path.exists():
        warnings.append(f"missing optional sector watchlist input: {label}")
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        warnings.append(f"invalid sector watchlist JSON input: {label}")
        return default


def _candidate_index(rows: Any) -> dict[str, dict[str, Any]]:
    output: dict[str, dict[str, Any]] = {}
    for item in _rows(rows):
        ticker = str(item.get("ticker") or "").upper()
        if ticker:
            output[ticker] = dict(item)
    return output


def _merge_candidate_context(index: dict[str, dict[str, Any]], rows: Any) -> None:
    for item in _rows(rows):
        ticker = str(item.get("ticker") or "").upper()
        if not ticker:
            continue
        index.setdefault(ticker, {})
        for key, value in item.items():
            if index[ticker].get(key) in (None, "", [], {}) and value not in (None, "", [], {}):
                index[ticker][key] = value


def _by_ticker(rows: Any) -> dict[str, dict[str, Any]]:
    output: dict[str, dict[str, Any]] = {}
    for item in _rows(rows):
        ticker = str(item.get("ticker") or "").upper()
        if ticker:
            output[ticker] = item
    return output


def _signals_by_ticker(payload: Any) -> dict[str, dict[str, Any]]:
    return _by_ticker(payload.get("signals", []) if isinstance(payload, dict) else payload)


def _alerts_by_ticker(payload: Any) -> dict[str, list[dict[str, Any]]]:
    rows = payload.get("alerts", []) if isinstance(payload, dict) else payload
    output: dict[str, list[dict[str, Any]]] = {}
    for item in _rows(rows):
        ticker = str(item.get("ticker") or "").upper()
        if ticker:
            output.setdefault(ticker, []).append(item)
    return output


def _stale_flags_by_ticker(payload: Any) -> dict[str, list[str]]:
    rows = payload.get("candidate_freshness", []) if isinstance(payload, dict) else []
    output: dict[str, list[str]] = {}
    for item in _rows(rows):
        ticker = str(item.get("ticker") or "").upper()
        if ticker:
            output[ticker] = [str(flag) for flag in _list(item.get("stale_flags"))]
    return output


def _rows(rows: Any) -> list[dict[str, Any]]:
    if isinstance(rows, list):
        return [item for item in rows if isinstance(item, dict)]
    if isinstance(rows, dict):
        nested = []
        for value in rows.values():
            if isinstance(value, list):
                nested.extend(item for item in value if isinstance(item, dict))
        return nested
    return []


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _number(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _signal_rank(signal: Any) -> int:
    order = {"STRONG_BUY": 0, "BUY": 1, "HOLD": 2, "WATCH": 3, "SELL_REVIEW": 4, "SELL": 5, "AVOID": 6, "NEEDS_REVIEW": 7, "DATA_BLOCKED": 8}
    return order.get(str(signal or ""), 99)
