"""Track forward windows for technical signal events using local data only."""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path
from typing import Any

from ..config import resolve_path
from ..technical_indicators.ohlcv_adapter import discover_local_price_history
from .technical_performance_types import TechnicalOutcomeWindow


def track_outcome_windows(events: list[dict[str, Any]], config: dict[str, Any]) -> list[dict[str, Any]]:
    windows = {str(key): int(value) for key, value in config.get("windows", {}).items()}
    if not windows:
        windows = {"one_day": 1, "one_week": 5, "one_month": 21, "three_months": 63}
    m6_by_ticker = _m6_outcomes_by_ticker(config)
    records: list[dict[str, Any]] = []
    for event in events:
        for window_name, trading_days in windows.items():
            m6 = _from_m6(event, window_name, trading_days, m6_by_ticker.get(_ticker(event)))
            if m6:
                records.append(m6.to_dict())
                continue
            records.append(_from_local_ohlcv(event, window_name, trading_days, config).to_dict())
    return records


def write_outcome_windows(windows: list[dict[str, Any]], config: dict[str, Any]) -> str:
    path = resolve_path(config.get("output", {}).get("technical_outcome_windows_json", "projects/alphahunter/output/nightly/technical_performance/technical_outcome_windows.json"))
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": _utc_now(),
        "provider_calls_made": 0,
        "fmp_calls_made": 0,
        "local_only_mode": True,
        "outcome_windows": windows,
    }
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return str(path)


def _from_m6(event: dict[str, Any], window_name: str, trading_days: int, m6: dict[str, Any] | None) -> TechnicalOutcomeWindow | None:
    if not m6:
        return None
    outcome = m6.get("outcome", {}) if isinstance(m6.get("outcome"), dict) else m6
    windows = outcome.get("outcome_windows", {}) if isinstance(outcome, dict) else {}
    source_window = windows.get(window_name) if isinstance(windows, dict) else None
    if not isinstance(source_window, dict):
        return None
    status = str(source_window.get("status") or "pending")
    return_value = _float(source_window.get("return_value") or source_window.get("forward_return"))
    return TechnicalOutcomeWindow(
        event_id=str(event.get("event_id")),
        ticker=_ticker(event),
        event_date=str(event.get("event_date") or ""),
        window_name=window_name,
        trading_days=trading_days,
        entry_price=_float(outcome.get("selection_price") or event.get("price_at_event")),
        target_price=_float(source_window.get("target_price")),
        target_date=source_window.get("target_price_date") or source_window.get("target_date"),
        forward_return=return_value,
        max_gain=_float(outcome.get("max_gain_since_selection")),
        max_drawdown=_float(outcome.get("max_drawdown_since_selection")),
        status=status,
        pending_reason=None if status == "completed" else status,
        source="m6_candidate_outcomes",
    )


def _from_local_ohlcv(event: dict[str, Any], window_name: str, trading_days: int, config: dict[str, Any]) -> TechnicalOutcomeWindow:
    ticker = _ticker(event)
    history, _source = discover_local_price_history(ticker, event, config)
    prices = _normalized_prices(history)
    if not prices:
        return _window(event, window_name, trading_days, status="unavailable", pending_reason="missing_local_price_data", source="local_ohlcv")
    event_date = str(event.get("event_date") or "")
    start_index = _index_on_or_after(prices, event_date)
    if start_index is None:
        return _window(event, window_name, trading_days, status="unavailable", pending_reason="event_date_not_in_local_price_data", source="local_ohlcv")
    target_index = start_index + trading_days
    entry_price = prices[start_index]["close"]
    if target_index >= len(prices):
        pending = _date_not_elapsed(prices[-1]["date"], event_date, trading_days)
        return _window(
            event,
            window_name,
            trading_days,
            entry_price=entry_price,
            status="pending" if pending else "unavailable",
            pending_reason="window_not_elapsed" if pending else "missing_future_local_price_data",
            source="local_ohlcv",
        )
    target = prices[target_index]
    segment = prices[start_index : target_index + 1]
    max_price = max(row["close"] for row in segment)
    min_price = min(row["close"] for row in segment)
    return _window(
        event,
        window_name,
        trading_days,
        entry_price=entry_price,
        target_price=target["close"],
        target_date=target["date"],
        forward_return=(target["close"] / entry_price) - 1 if entry_price else None,
        max_gain=(max_price / entry_price) - 1 if entry_price else None,
        max_drawdown=(min_price / entry_price) - 1 if entry_price else None,
        status="completed",
        source="local_ohlcv",
    )


def _window(event: dict[str, Any], window_name: str, trading_days: int, **kwargs: Any) -> TechnicalOutcomeWindow:
    return TechnicalOutcomeWindow(
        event_id=str(event.get("event_id")),
        ticker=_ticker(event),
        event_date=str(event.get("event_date") or ""),
        window_name=window_name,
        trading_days=trading_days,
        **kwargs,
    )


def _m6_outcomes_by_ticker(config: dict[str, Any]) -> dict[str, dict[str, Any]]:
    path_value = config.get("input_files", {}).get("candidate_outcomes_json")
    if not path_value:
        return {}
    path = resolve_path(path_value)
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    rows = payload if isinstance(payload, list) else payload.get("outcomes", []) if isinstance(payload, dict) else []
    output = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        ticker = _ticker(row.get("selection", {}) if isinstance(row.get("selection"), dict) else row.get("outcome", {}) if isinstance(row.get("outcome"), dict) else row)
        if ticker:
            output[ticker] = row
    return output


def _normalized_prices(history: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for row in history:
        if not isinstance(row, dict):
            continue
        row_date = row.get("date") or row.get("timestamp") or row.get("datetime") or row.get("Date")
        close = _float(row.get("adjusted_close") or row.get("adj_close") or row.get("close") or row.get("Close"))
        if row_date and close is not None:
            rows.append({"date": str(row_date)[:10], "close": close})
    return sorted(rows, key=lambda item: item["date"])


def _index_on_or_after(prices: list[dict[str, Any]], event_date: str) -> int | None:
    for index, row in enumerate(prices):
        if row["date"] >= event_date:
            return index
    return None


def _date_not_elapsed(last_date: str, event_date: str, trading_days: int) -> bool:
    try:
        return (date.fromisoformat(last_date[:10]) - date.fromisoformat(event_date[:10])).days < max(trading_days, 1) * 2
    except ValueError:
        return True


def _ticker(row: Any) -> str:
    if not isinstance(row, dict):
        return ""
    return str(row.get("ticker") or row.get("symbol") or "").strip().upper()


def _float(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _utc_now() -> str:
    return datetime.now().astimezone().replace(microsecond=0).isoformat()
