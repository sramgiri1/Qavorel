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


def score_rank_key(score: Any, ticker: Any, *, digits: int = 2) -> tuple[float, str]:
    """Sort descending by rounded score, then ascending by ticker."""
    return (-rounded_score(score, digits), str(ticker or "").upper())
