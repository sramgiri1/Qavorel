"""Deterministic ranking helpers for nightly selection."""

from __future__ import annotations

from typing import Any


def rounded_score(value: Any, digits: int = 2) -> float:
    try:
        if value is None or value == "":
            return 0.0
        return round(float(value), digits)
    except (TypeError, ValueError):
        return 0.0


# Pre-declared robustness band. Scores closer than this are treated as a tie
# for retention; this is not fit to backtest results.
RANK_BAND = 0.50


def score_rank_key(score: Any, ticker: Any, *, digits: int = 2) -> tuple[float, str]:
    """Sort descending by rounded score, then ascending by ticker."""
    return (-rounded_score(score, digits), str(ticker or "").upper())


def retain_within_band(
    ranked: list[dict[str, Any]],
    previous_tickers: list[str],
    *,
    score_key: str,
    top_n: int,
    band: float = RANK_BAND,
) -> list[dict[str, Any]]:
    """Keep a previous pick when a challenger wins by less than the declared band."""
    if not ranked or not previous_tickers:
        return ranked[:top_n]
    by_ticker = {str(item.get("ticker") or "").upper(): item for item in ranked}
    selected: list[dict[str, Any]] = []
    used: set[str] = set()
    for ticker in previous_tickers:
        item = by_ticker.get(str(ticker).upper())
        if item is None:
            continue
        selected.append(item)
        used.add(str(ticker).upper())
        if len(selected) >= top_n:
            break
    for item in ranked:
        ticker = str(item.get("ticker") or "").upper()
        if ticker in used:
            continue
        if len(selected) < top_n:
            selected.append(item)
            used.add(ticker)
            continue
        weakest = min(selected, key=lambda row: (rounded_score(row.get(score_key)), str(row.get("ticker") or "")))
        challenger_score = rounded_score(item.get(score_key))
        incumbent_score = rounded_score(weakest.get(score_key))
        if challenger_score - incumbent_score >= band:
            selected.remove(weakest)
            used.discard(str(weakest.get("ticker") or "").upper())
            selected.append(item)
            used.add(ticker)
    selected.sort(key=lambda row: score_rank_key(row.get(score_key), row.get("ticker")))
    return selected[:top_n]
