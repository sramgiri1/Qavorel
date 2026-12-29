"""Performance metrics for the selection-path replay."""

from __future__ import annotations

import math
import statistics
from datetime import datetime
from typing import Any


def total_return(start_value: float, end_value: float) -> float:
    return (end_value / start_value - 1.0) if start_value else 0.0


def cagr(start_value: float, end_value: float, start_date: str, end_date: str) -> float:
    days = max((datetime.fromisoformat(end_date) - datetime.fromisoformat(start_date)).days, 1)
    years = days / 365.25
    if start_value <= 0 or end_value <= 0 or years <= 0:
        return 0.0
    return (end_value / start_value) ** (1 / years) - 1.0


def max_drawdown(equity_curve: list[dict[str, Any]]) -> float:
    peak = None
    worst = 0.0
    for point in equity_curve:
        value = float(point["value"])
        peak = value if peak is None else max(peak, value)
        if peak:
            worst = min(worst, value / peak - 1.0)
    return worst


def daily_returns(equity_curve: list[dict[str, Any]]) -> list[float]:
    returns = []
    for previous, current in zip(equity_curve, equity_curve[1:]):
        prev = float(previous["value"])
        returns.append((float(current["value"]) / prev - 1.0) if prev else 0.0)
    return returns


def sharpe_ratio(returns: list[float], risk_free_rate: float = 0.0) -> float | None:
    if len(returns) < 2:
        return None
    vol = statistics.stdev(returns) * math.sqrt(252)
    if vol == 0:
        return None
    average = statistics.mean(returns) * 252
    return (average - risk_free_rate) / vol


def summarize_trades(trades: list[dict[str, Any]]) -> dict[str, Any]:
    closed = [trade for trade in trades if trade.get("return_pct") is not None]
    wins = [float(trade["return_pct"]) for trade in closed if float(trade["return_pct"]) > 0]
    losses = [float(trade["return_pct"]) for trade in closed if float(trade["return_pct"]) <= 0]
    return {
        "trade_count": len(closed),
        "win_rate": (len(wins) / len(closed)) if closed else 0.0,
        "average_win": statistics.mean(wins) if wins else None,
        "average_loss": statistics.mean(losses) if losses else None,
    }


def turnover_rate(previous: list[str], current: list[str]) -> float:
    prev = set(previous)
    curr = set(current)
    if not prev and not curr:
        return 0.0
    union = prev | curr
    return 1.0 - (len(prev & curr) / len(union) if union else 1.0)


def sleeve_metrics(
    *,
    equity_curve: list[dict[str, Any]],
    trades: list[dict[str, Any]],
    exposures: list[float],
    turnovers: list[float],
) -> dict[str, Any]:
    if not equity_curve:
        return {}
    start = equity_curve[0]
    end = equity_curve[-1]
    trade_stats = summarize_trades(trades)
    return {
        "start_date": start["date"],
        "end_date": end["date"],
        "start_value": start["value"],
        "end_value": end["value"],
        "total_return": round(total_return(float(start["value"]), float(end["value"])), 6),
        "cagr": round(cagr(float(start["value"]), float(end["value"]), start["date"], end["date"]), 6),
        "max_drawdown": round(max_drawdown(equity_curve), 6),
        "sharpe": None if sharpe_ratio(daily_returns(equity_curve)) is None else round(sharpe_ratio(daily_returns(equity_curve)), 4),
        "win_rate": round(trade_stats["win_rate"], 4),
        "average_win": None if trade_stats["average_win"] is None else round(trade_stats["average_win"], 6),
        "average_loss": None if trade_stats["average_loss"] is None else round(trade_stats["average_loss"], 6),
        "trade_count": trade_stats["trade_count"],
        "exposure": round(statistics.mean(exposures), 4) if exposures else 0.0,
        "average_turnover": round(statistics.mean(turnovers), 4) if turnovers else 0.0,
    }
