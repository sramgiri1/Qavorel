"""Benchmark return helpers for lightweight backtests."""

from __future__ import annotations

from typing import Any

from .backtest_types import BenchmarkWindowResult


class BenchmarkProvider:
    def __init__(self, symbol: str = "SPY", price_data: dict[str, list[dict[str, Any]]] | None = None) -> None:
        self.symbol = symbol
        self.price_data = price_data or {}
        self.warnings: list[str] = []

    def window_return(self, selection_date: str, window_name: str, trading_days: int) -> BenchmarkWindowResult:
        rows = sorted(self.price_data.get(self.symbol, []), key=lambda row: row.get("date", ""))
        if not rows:
            self.warnings.append("benchmark_missing")
            return BenchmarkWindowResult(self.symbol, selection_date, window_name, trading_days, None, None, None, None, "unavailable", ["benchmark_missing"])
        start_index = _start_index(rows, selection_date)
        if start_index is None:
            self.warnings.append("benchmark_start_price_missing")
            return BenchmarkWindowResult(self.symbol, selection_date, window_name, trading_days, None, None, None, None, "unavailable", ["benchmark_start_price_missing"])
        target_index = start_index + trading_days
        start_price = _price(rows[start_index])
        if target_index >= len(rows):
            return BenchmarkWindowResult(self.symbol, selection_date, window_name, trading_days, start_price, None, None, None, "pending", ["benchmark_window_pending"])
        target_price = _price(rows[target_index])
        benchmark_return = _return(start_price, target_price)
        return BenchmarkWindowResult(
            symbol=self.symbol,
            selection_date=selection_date,
            window_name=window_name,
            trading_days=trading_days,
            start_price=start_price,
            target_price=target_price,
            target_price_date=rows[target_index].get("date"),
            benchmark_return=benchmark_return,
            status="complete" if benchmark_return is not None else "unavailable",
        )


def _start_index(rows: list[dict[str, Any]], selection_date: str) -> int | None:
    for index, row in enumerate(rows):
        if row.get("date") >= selection_date:
            return index
    return None


def _price(row: dict[str, Any]) -> float | None:
    value = row.get("adjusted_close", row.get("close"))
    return float(value) if isinstance(value, (int, float)) else None


def _return(start: float | None, end: float | None) -> float | None:
    if not isinstance(start, (int, float)) or not isinstance(end, (int, float)) or start == 0:
        return None
    return end / start - 1
