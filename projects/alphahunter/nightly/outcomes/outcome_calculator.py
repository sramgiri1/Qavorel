"""Forward outcome calculations for tracked scanner candidates."""

from __future__ import annotations

from datetime import date
from statistics import median
from typing import Any

from .outcome_types import CandidateOutcome, OutcomeWindow, PricePoint
from .selection_recorder import current_rank_map


def calculate_outcomes(
    stored_records: list[dict[str, Any]],
    current_candidates: list[dict[str, Any]],
    price_tracker: Any,
    config: dict[str, Any],
    generated_at: str,
) -> list[dict[str, Any]]:
    ranks = current_rank_map(current_candidates)
    windows = config.get("tracking_windows", {})
    outcomes = []
    for record in stored_records:
        selection = record.get("selection", record)
        ticker = selection.get("ticker")
        series = price_tracker.get_price_series(ticker) if ticker else []
        outcome = calculate_candidate_outcome(selection, ranks.get(ticker), series, windows, generated_at)
        outcomes.append({"selection": selection, "outcome": outcome.to_dict()})
    return outcomes


def calculate_candidate_outcome(
    selection: dict[str, Any],
    current_rank_entry: dict[str, Any] | None,
    price_series: list[PricePoint],
    tracking_windows: dict[str, int],
    generated_at: str,
) -> CandidateOutcome:
    warnings: list[str] = []
    errors: list[str] = []
    selection_price = _number(selection.get("selection_price"))
    selection_price_date = selection.get("selection_price_date") or selection.get("selection_date")
    current_point = price_series[-1] if price_series else None
    if current_rank_entry:
        candidate = current_rank_entry["candidate"]
        signals = candidate.get("signals", {})
        current_price = (current_point.price if current_point else None) or _number(signals.get("latest_price"))
        current_brain = _number((candidate.get("brain_v2") or {}).get("brain_v2_score"))
        current_quality = candidate.get("quality_status") or None
        current_risk_flags = list(candidate.get("risk_flags") or [])
    else:
        current_price = current_point.price if current_point else None
        current_brain = None
        current_quality = None
        current_risk_flags = []
    if selection_price is None:
        errors.append("selection_price_unavailable")
    if current_price is None:
        warnings.append("current_price_unavailable")
    current_return = _return(selection_price, current_price)
    future_points = [point for point in price_series if point.date > str(selection_price_date)]
    outcome_windows = {}
    for name, trading_days in tracking_windows.items():
        outcome_windows[name] = _window(name, int(trading_days), selection_price, selection_price_date, future_points).to_dict()
    max_gain, max_drawdown = _gain_drawdown(selection_price, [point.price for point in future_points] + ([current_price] if isinstance(current_price, (int, float)) else []))
    trading_days_since = len(future_points)
    status = _status(outcome_windows, errors)
    selected_rank = int(selection.get("selection_rank") or 0)
    current_rank = current_rank_entry["rank"] if current_rank_entry else None
    selection_brain = _number(selection.get("brain_v2_score"))
    return CandidateOutcome(
        selection_id=selection.get("selection_id"),
        ticker=selection.get("ticker"),
        company_name=selection.get("company_name"),
        selection_date=selection.get("selection_date"),
        current_date=generated_at[:10],
        selection_rank=selected_rank,
        current_rank=current_rank,
        current_brain_v2_score=current_brain,
        selection_brain_v2_score=selection_brain,
        brain_score_change=(current_brain - selection_brain) if isinstance(current_brain, float) and isinstance(selection_brain, float) else None,
        selection_price=selection_price,
        current_price=current_price,
        current_return=current_return,
        outcome_windows=outcome_windows,
        max_gain_since_selection=max_gain,
        max_drawdown_since_selection=max_drawdown,
        days_since_selection=_calendar_days(selection.get("selection_date"), generated_at[:10]),
        trading_days_since_selection=trading_days_since,
        stayed_in_top_25=current_rank is not None,
        dropped_from_top_25=current_rank is None,
        current_quality_status=current_quality,
        original_quality_status=selection.get("quality_status", "unknown"),
        risk_flags_at_selection=list(selection.get("risk_flags") or []),
        current_risk_flags=current_risk_flags,
        status=status,
        warnings=warnings,
        errors=errors,
    )


def _window(name: str, trading_days: int, selection_price: float | None, selection_price_date: str, future_points: list[PricePoint]) -> OutcomeWindow:
    if selection_price is None:
        return OutcomeWindow(window_name=name, trading_days=trading_days, status="unavailable")
    if len(future_points) < trading_days:
        return OutcomeWindow(window_name=name, trading_days=trading_days, status="pending")
    target = future_points[trading_days - 1]
    return OutcomeWindow(
        window_name=name,
        trading_days=trading_days,
        target_date=target.date,
        target_price=target.price,
        target_price_date=target.date,
        return_value=_return(selection_price, target.price),
        status="complete",
    )


def _gain_drawdown(selection_price: float | None, prices: list[float | None]) -> tuple[float | None, float | None]:
    clean = [price for price in prices if isinstance(price, (int, float))]
    if selection_price is None or not clean:
        return None, None
    return max(price / selection_price - 1 for price in clean), min(price / selection_price - 1 for price in clean)


def _status(windows: dict[str, dict[str, Any]], errors: list[str]) -> str:
    if errors:
        return "error"
    statuses = {window.get("status") for window in windows.values()}
    if statuses == {"complete"}:
        return "matured"
    if "complete" in statuses:
        return "partially_matured"
    return "active"


def _return(start: float | None, end: float | None) -> float | None:
    if not isinstance(start, (int, float)) or not isinstance(end, (int, float)) or start == 0:
        return None
    return end / start - 1


def _number(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) else None


def _calendar_days(start: str | None, end: str | None) -> int:
    try:
        return (date.fromisoformat(str(end)) - date.fromisoformat(str(start))).days
    except ValueError:
        return 0


def median_or_none(values: list[float]) -> float | None:
    return median(values) if values else None
