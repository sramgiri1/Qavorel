"""Performance metrics for AlphaHunter backtests."""

from __future__ import annotations

import math
import statistics
from collections import defaultdict
from datetime import datetime
from typing import Any

from drawdown_analysis import max_drawdown


def total_return(start_value: float, end_value: float) -> float:
    return end_value / start_value - 1 if start_value else 0.0


def cagr(start_value: float, end_value: float, start_date: str, end_date: str) -> float:
    days = max((datetime.fromisoformat(end_date) - datetime.fromisoformat(start_date)).days, 1)
    years = days / 365.25
    return (end_value / start_value) ** (1 / years) - 1 if start_value > 0 and years > 0 else 0.0


def daily_returns(equity_curve: list[dict[str, Any]]) -> list[float]:
    returns = []
    for previous, current in zip(equity_curve, equity_curve[1:]):
        returns.append(total_return(previous["value"], current["value"]))
    return returns


def monthly_returns(equity_curve: list[dict[str, Any]]) -> dict[str, float]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for point in equity_curve:
        grouped[point["date"][:7]].append(point)
    return {month: total_return(points[0]["value"], points[-1]["value"]) for month, points in grouped.items()}


def annual_returns(equity_curve: list[dict[str, Any]]) -> dict[str, float]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for point in equity_curve:
        grouped[point["date"][:4]].append(point)
    return {year: total_return(points[0]["value"], points[-1]["value"]) for year, points in grouped.items()}


def volatility(returns: list[float], periods_per_year: int = 252) -> float:
    if len(returns) < 2:
        return 0.0
    return statistics.stdev(returns) * math.sqrt(periods_per_year)


def downside_volatility(returns: list[float], periods_per_year: int = 252) -> float:
    downside = [value for value in returns if value < 0]
    if len(downside) < 2:
        return 0.0
    return statistics.stdev(downside) * math.sqrt(periods_per_year)


def sharpe_ratio(returns: list[float], risk_free_rate: float = 0.0) -> float | None:
    vol = volatility(returns)
    if vol == 0:
        return None
    average = statistics.mean(returns) * 252
    return (average - risk_free_rate) / vol


def sortino_ratio(returns: list[float], risk_free_rate: float = 0.0) -> float | None:
    down_vol = downside_volatility(returns)
    if down_vol == 0:
        return None
    average = statistics.mean(returns) * 252
    return (average - risk_free_rate) / down_vol


def win_rate(returns: list[float]) -> float:
    return sum(1 for value in returns if value > 0) / len(returns) if returns else 0.0


def average_winner(returns: list[float]) -> float | None:
    winners = [value for value in returns if value > 0]
    return statistics.mean(winners) if winners else None


def average_loser(returns: list[float]) -> float | None:
    losers = [value for value in returns if value < 0]
    return statistics.mean(losers) if losers else None


def profit_factor(returns: list[float]) -> float | None:
    gains = sum(value for value in returns if value > 0)
    losses = abs(sum(value for value in returns if value < 0))
    if losses == 0:
        return None
    return gains / losses


def turnover(trades: list[dict[str, Any]], average_portfolio_value: float) -> float:
    if average_portfolio_value <= 0:
        return 0.0
    return sum(abs(trade["notional"]) for trade in trades) / average_portfolio_value


def average_holding_period(holdings_by_rebalance: list[dict[str, Any]]) -> float | None:
    if not holdings_by_rebalance:
        return None
    counts = [len(snapshot.get("positions", {})) for snapshot in holdings_by_rebalance]
    return statistics.mean(counts) if counts else None


def exposure_percentage(equity_curve: list[dict[str, Any]]) -> float:
    if not equity_curve:
        return 0.0
    return statistics.mean(point.get("exposure", 0.0) for point in equity_curve)


def cash_percentage(equity_curve: list[dict[str, Any]]) -> float:
    if not equity_curve:
        return 0.0
    return statistics.mean(point.get("cash_percentage", 0.0) for point in equity_curve)


def trade_count(trades: list[dict[str, Any]]) -> int:
    return len(trades)


def calculate_metrics(equity_curve: list[dict[str, Any]], trades: list[dict[str, Any]], holdings_by_rebalance: list[dict[str, Any]]) -> dict[str, Any]:
    if not equity_curve:
        return {}
    returns = daily_returns(equity_curve)
    avg_value = statistics.mean(point["value"] for point in equity_curve)
    return {
        "total_return": total_return(equity_curve[0]["value"], equity_curve[-1]["value"]),
        "cagr": cagr(equity_curve[0]["value"], equity_curve[-1]["value"], equity_curve[0]["date"], equity_curve[-1]["date"]),
        "volatility": volatility(returns),
        "sharpe_ratio": sharpe_ratio(returns),
        "sortino_ratio": sortino_ratio(returns),
        "max_drawdown": max_drawdown(equity_curve),
        "win_rate": win_rate(returns),
        "average_winner": average_winner(returns),
        "average_loser": average_loser(returns),
        "profit_factor": profit_factor(returns),
        "turnover": turnover(trades, avg_value),
        "average_holding_period": average_holding_period(holdings_by_rebalance),
        "exposure_percentage": exposure_percentage(equity_curve),
        "cash_percentage": cash_percentage(equity_curve),
        "trade_count": trade_count(trades),
    }
