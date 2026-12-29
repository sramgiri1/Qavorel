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


def apply_top_n_retention(
    candidates: list[dict[str, Any]],
    previous_tickers: list[str],
    *,
    score_key: str,
    top_n: int,
    selected: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Keep a previous top-n name unless a current selection beats it by the declared band."""
    current = list(selected or candidates[:top_n])[:top_n]
    if not previous_tickers or not candidates:
        return current
    by_ticker = {str(item.get("ticker") or "").upper(): item for item in candidates}
    selected_tickers = {str(item.get("ticker") or "").upper() for item in current}
    for ticker in previous_tickers:
        key = str(ticker).upper()
        previous = by_ticker.get(key)
        if previous is None or key in selected_tickers or not current:
            continue
        weakest = min(current, key=lambda row: (rounded_score(row.get(score_key)), str(row.get("ticker") or "")))
        if rounded_score(weakest.get(score_key)) - rounded_score(previous.get(score_key)) >= RANK_BAND:
            continue
        trial = [row for row in current if row is not weakest] + [previous]
        if not _sector_ok(trial) or not _emerging_membership_ok(trial, current):
            continue
        current = trial
        selected_tickers.discard(str(weakest.get("ticker") or "").upper())
        selected_tickers.add(key)
    current.sort(key=lambda row: score_rank_key(row.get(score_key), row.get("ticker")))
    return current[:top_n]


def _sector_ok(rows: list[dict[str, Any]], *, max_per_sector: int = 2) -> bool:
    counts: dict[str, int] = {}
    for row in rows:
        sector = str(row.get("sector") or "Unknown")
        counts[sector] = counts.get(sector, 0) + 1
        if counts[sector] > max_per_sector:
            return False
    return True


def _emerging_membership_ok(trial: list[dict[str, Any]], current: list[dict[str, Any]]) -> bool:
    current_has_sp500 = any(item.get("sp500_member", True) for item in current)
    trial_has_sp500 = any(item.get("sp500_member", True) for item in trial)
    return current_has_sp500 or not trial_has_sp500
