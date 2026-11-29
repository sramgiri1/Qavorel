"""Benchmark comparison helpers for AlphaHunter backtests."""

from __future__ import annotations

import math
import statistics
from typing import Any

from drawdown_analysis import max_drawdown
from performance_metrics import cagr, daily_returns, total_return, volatility


def benchmark_equity_curve(prices: list[dict[str, Any]], initial_capital: float) -> list[dict[str, Any]]:
    if not prices:
        return []
    start_price = float(prices[0].get("adjusted_close") or prices[0]["close"])
    shares = initial_capital / start_price if start_price else 0
    return [
        {"date": record["date"], "value": shares * float(record.get("adjusted_close") or record["close"])}
        for record in prices
    ]


def correlation(series_a: list[float], series_b: list[float]) -> float | None:
    if len(series_a) != len(series_b) or len(series_a) < 2:
        return None
    mean_a = statistics.mean(series_a)
    mean_b = statistics.mean(series_b)
    numerator = sum((a - mean_a) * (b - mean_b) for a, b in zip(series_a, series_b))
    denom_a = math.sqrt(sum((a - mean_a) ** 2 for a in series_a))
    denom_b = math.sqrt(sum((b - mean_b) ** 2 for b in series_b))
    if denom_a == 0 or denom_b == 0:
        return None
    return numerator / (denom_a * denom_b)


def beta_vs_benchmark(strategy_returns: list[float], benchmark_returns: list[float]) -> float | None:
    if len(strategy_returns) != len(benchmark_returns) or len(strategy_returns) < 2:
        return None
    mean_b = statistics.mean(benchmark_returns)
    variance = sum((value - mean_b) ** 2 for value in benchmark_returns)
    if variance == 0:
        return None
    mean_s = statistics.mean(strategy_returns)
    covariance = sum((s - mean_s) * (b - mean_b) for s, b in zip(strategy_returns, benchmark_returns))
    return covariance / variance


def information_ratio(strategy_returns: list[float], benchmark_returns: list[float]) -> float | None:
    if len(strategy_returns) != len(benchmark_returns) or len(strategy_returns) < 2:
        return None
    excess = [s - b for s, b in zip(strategy_returns, benchmark_returns)]
    tracking_error = statistics.stdev(excess) if len(excess) > 1 else 0.0
    if tracking_error == 0:
        return None
    return statistics.mean(excess) / tracking_error


def compare_to_benchmark(strategy_curve: list[dict[str, Any]], benchmark_prices: list[dict[str, Any]], initial_capital: float, benchmark_symbol: str) -> dict[str, Any]:
    bench_curve = benchmark_equity_curve(benchmark_prices, initial_capital)
    if not strategy_curve or not bench_curve:
        return {
            "benchmark_symbol": benchmark_symbol,
            "final_value": 0.0,
            "total_return": 0.0,
            "cagr": 0.0,
            "volatility": 0.0,
            "max_drawdown": 0.0,
            "alpha_vs_benchmark": 0.0,
            "beta_vs_benchmark": None,
            "correlation": None,
            "information_ratio": None,
            "excess_return": 0.0,
            "equity_curve": bench_curve,
        }
    strategy_returns = daily_returns(strategy_curve)
    bench_returns = daily_returns(bench_curve)
    paired_len = min(len(strategy_returns), len(bench_returns))
    strategy_returns = strategy_returns[:paired_len]
    bench_returns = bench_returns[:paired_len]
    bench_total = total_return(bench_curve[0]["value"], bench_curve[-1]["value"])
    strategy_total = total_return(strategy_curve[0]["value"], strategy_curve[-1]["value"])
    return {
        "benchmark_symbol": benchmark_symbol,
        "final_value": bench_curve[-1]["value"],
        "total_return": bench_total,
        "cagr": cagr(bench_curve[0]["value"], bench_curve[-1]["value"], bench_curve[0]["date"], bench_curve[-1]["date"]),
        "volatility": volatility(bench_returns),
        "max_drawdown": max_drawdown(bench_curve),
        "alpha_vs_benchmark": strategy_total - bench_total,
        "beta_vs_benchmark": beta_vs_benchmark(strategy_returns, bench_returns),
        "correlation": correlation(strategy_returns, bench_returns),
        "information_ratio": information_ratio(strategy_returns, bench_returns),
        "excess_return": strategy_total - bench_total,
        "equity_curve": bench_curve,
    }
