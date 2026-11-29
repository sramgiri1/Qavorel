"""Relative strength helpers for ticker reports."""

from __future__ import annotations

from typing import Any

from .ticker_technical_analysis import pct_return


def compute_relative_strength(
    ticker_rows: list[dict[str, Any]],
    spy_rows: list[dict[str, Any]] | None = None,
    sector_rows: list[dict[str, Any]] | None = None,
    *,
    sector_etf: str = "SPY",
) -> dict[str, Any]:
    ticker = _closes(ticker_rows)
    spy = _closes(spy_rows or [])
    sector = _closes(sector_rows or [])
    payload: dict[str, Any] = {"sector_etf": sector_etf, "status": "available" if ticker else "unavailable"}
    for period in (20, 60, 120):
        ticker_ret = pct_return(ticker, period)
        spy_ret = pct_return(spy, period)
        sector_ret = pct_return(sector, period)
        payload[f"ticker_return_{period}d"] = _round(ticker_ret)
        payload[f"ticker_vs_spy_{period}d"] = _round(ticker_ret - spy_ret if ticker_ret is not None and spy_ret is not None else None)
        payload[f"ticker_vs_sector_{period}d"] = _round(ticker_ret - sector_ret if ticker_ret is not None and sector_ret is not None else None)
    score = payload.get("ticker_vs_spy_60d")
    payload["relative_strength_label"] = "strong" if score is not None and score > 5 else "weak" if score is not None and score < -5 else "neutral"
    return payload


def _closes(rows: list[dict[str, Any]]) -> list[float]:
    output = []
    for row in rows:
        try:
            output.append(float(row.get("close")))
        except (TypeError, ValueError):
            continue
    return output


def _round(value: Any) -> float | None:
    try:
        if value is None:
            return None
        return round(float(value), 4)
    except (TypeError, ValueError):
        return None
