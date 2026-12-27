"""Lag outcome and backtest features so same-night updates cannot leak into calibration."""

from __future__ import annotations

from datetime import date
from typing import Any

from projects.alphahunter.trading.market_calendar import add_trading_sessions, trading_date


OUTCOME_FEATURE_KEYS = (
    "current_return",
    "max_drawdown_since_selection",
    "max_drawdown",
    "weak_outcome",
    "outcome_windows",
    "latest_price",
    "latest_price_date",
)


def lag_outcome_context(
    outcome: dict[str, Any] | None,
    *,
    as_of: str | date | None = None,
    min_lag_sessions: int = 1,
) -> dict[str, Any]:
    if not isinstance(outcome, dict) or not outcome:
        return {}
    as_of_date = trading_date(as_of)
    cutoff = add_trading_sessions(as_of_date, -max(1, int(min_lag_sessions)))
    outcome_date = _outcome_as_of(outcome)
    if outcome_date is None:
        lagged = {key: value for key, value in outcome.items() if key not in OUTCOME_FEATURE_KEYS}
        lagged["outcome_lag_applied"] = True
        lagged["outcome_lag_reason"] = "missing_outcome_as_of"
        lagged["calibration_as_of"] = as_of_date.isoformat()
        lagged["outcome_cutoff_date"] = cutoff.isoformat()
        return lagged
    if outcome_date > cutoff:
        lagged = {key: value for key, value in outcome.items() if key not in OUTCOME_FEATURE_KEYS}
        lagged["outcome_lag_applied"] = True
        lagged["outcome_lag_reason"] = "same_night_or_unlagged_outcome"
        lagged["original_outcome_as_of"] = outcome_date.isoformat()
        lagged["calibration_as_of"] = as_of_date.isoformat()
        lagged["outcome_cutoff_date"] = cutoff.isoformat()
        return lagged
    lagged = dict(outcome)
    lagged["outcome_lag_applied"] = True
    lagged["calibration_as_of"] = as_of_date.isoformat()
    lagged["outcome_cutoff_date"] = cutoff.isoformat()
    return lagged


def freeze_backtest_summary(
    summary: dict[str, Any] | None,
    *,
    ticker: str | None = None,
    as_of: str | date | None = None,
    vintage: str | None = None,
) -> dict[str, Any]:
    payload = dict(summary or {})
    as_of_date = trading_date(as_of).isoformat()
    vintage_key = str(vintage or payload.get("vintage") or payload.get("generated_at") or as_of_date)[:10]
    by_date = payload.get("summaries_by_date") if isinstance(payload.get("summaries_by_date"), dict) else {}
    by_vintage = payload.get("summaries_by_vintage") if isinstance(payload.get("summaries_by_vintage"), dict) else {}
    by_ticker = payload.get("summaries_by_ticker") if isinstance(payload.get("summaries_by_ticker"), dict) else {}
    frozen = None
    ticker_key = str(ticker or "").upper()
    if ticker_key and ticker_key in by_ticker and isinstance(by_ticker[ticker_key], dict):
        frozen = dict(by_ticker[ticker_key])
    elif as_of_date in by_date and isinstance(by_date[as_of_date], dict):
        frozen = dict(by_date[as_of_date])
    elif vintage_key in by_vintage and isinstance(by_vintage[vintage_key], dict):
        frozen = dict(by_vintage[vintage_key])
    else:
        frozen = {key: value for key, value in payload.items() if key not in {"summaries_by_date", "summaries_by_vintage", "summaries_by_ticker"}}
    frozen["frozen_for_date"] = as_of_date
    frozen["frozen_for_vintage"] = vintage_key
    frozen["frozen_for_ticker"] = ticker_key or None
    frozen["shared_global_summary"] = False
    return frozen


def _outcome_as_of(outcome: dict[str, Any]) -> date | None:
    for key in ("as_of", "as_of_date", "updated_at", "generated_at", "latest_price_date", "outcome_date", "selection_date"):
        value = outcome.get(key)
        if value:
            try:
                return trading_date(str(value)[:10] if "T" not in str(value) else str(value))
            except ValueError:
                continue
    windows = outcome.get("outcome_windows") if isinstance(outcome.get("outcome_windows"), dict) else {}
    dates = []
    for window in windows.values():
        if isinstance(window, dict) and (window.get("target_price_date") or window.get("target_date")):
            try:
                dates.append(trading_date(str(window.get("target_price_date") or window.get("target_date"))[:10]))
            except ValueError:
                continue
    return max(dates) if dates else None
