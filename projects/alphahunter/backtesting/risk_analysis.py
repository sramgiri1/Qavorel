"""Risk analysis helpers for AlphaHunter backtests."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any


def concentration_by_position(positions: dict[str, dict[str, Any]]) -> dict[str, float]:
    total = sum(position.get("value", 0.0) for position in positions.values())
    if total <= 0:
        return {}
    return {ticker: position.get("value", 0.0) / total for ticker, position in positions.items()}


def concentration_by_sector(positions: dict[str, dict[str, Any]], universe_records: list[dict[str, Any]]) -> dict[str, float]:
    sector_by_ticker = {record["ticker"]: record.get("sector", "unknown") for record in universe_records}
    totals: dict[str, float] = defaultdict(float)
    total = 0.0
    for ticker, position in positions.items():
        value = position.get("value", 0.0)
        totals[sector_by_ticker.get(ticker, "unknown")] += value
        total += value
    return {sector: value / total for sector, value in totals.items()} if total else {}


def exposure_by_market_cap_bucket(positions: dict[str, dict[str, Any]], universe_records: list[dict[str, Any]]) -> dict[str, float]:
    bucket_by_ticker = {record["ticker"]: record.get("market_cap_bucket", "unknown") for record in universe_records}
    totals: dict[str, float] = defaultdict(float)
    total = 0.0
    for ticker, position in positions.items():
        value = position.get("value", 0.0)
        totals[bucket_by_ticker.get(ticker, "unknown")] += value
        total += value
    return {bucket: value / total for bucket, value in totals.items()} if total else {}


def turnover_analysis(trades: list[dict[str, Any]]) -> dict[str, Any]:
    by_date = Counter(trade["timestamp"] for trade in trades)
    return {"trade_count": len(trades), "trades_by_date": dict(by_date)}


def cash_drag_analysis(equity_curve: list[dict[str, Any]]) -> dict[str, float]:
    if not equity_curve:
        return {"average_cash_percentage": 0.0}
    return {"average_cash_percentage": sum(point.get("cash_percentage", 0.0) for point in equity_curve) / len(equity_curve)}


def risk_warning_summary(warnings: list[str]) -> dict[str, int]:
    counts = Counter()
    for warning in warnings:
        if "missing" in warning.lower():
            counts["missing_data"] += 1
        elif "weight" in warning.lower() or "concentration" in warning.lower():
            counts["concentration"] += 1
        else:
            counts["other"] += 1
    return dict(counts)
