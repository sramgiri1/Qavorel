"""Backtest result validation."""

from __future__ import annotations

import math
from typing import Any

from backtest_types import BacktestValidationResult
from point_in_time import assert_no_future_selection_data

BANNED_TERMS = [
    "buy",
    "sell",
    "invest now",
    "guaranteed",
    "sure thing",
    "skyrocket",
    "moonshot",
    "high-conviction trade",
    "financial advice",
    "next nvidia",
    "next sandisk",
]


def contains_recommendation_language(text: str) -> bool:
    lowered = text.lower()
    return any(term in lowered for term in BANNED_TERMS)


def validate_backtest_result(result: dict[str, Any]) -> BacktestValidationResult:
    errors: list[str] = []
    warnings: list[str] = []
    if result["start_date"] > result["end_date"]:
        errors.append("start_date must be before or equal to end_date")
    if result["initial_capital"] <= 0:
        errors.append("initial_capital must be positive")
    for strategy in result.get("strategies", []):
        if not strategy.get("equity_curve"):
            errors.append(f"{strategy.get('strategy_name')} missing equity curve")
        for trade in strategy.get("trades", []):
            for field in ["timestamp", "ticker", "quantity", "price", "cost"]:
                if field not in trade:
                    errors.append(f"trade missing {field}")
        if any(point.get("value", 0) < 0 for point in strategy.get("equity_curve", [])):
            errors.append(f"{strategy.get('strategy_name')} portfolio value became negative")
        if strategy.get("equity_curve") and abs(strategy["final_value"] - strategy["equity_curve"][-1]["value"]) > 0.01:
            errors.append(f"{strategy.get('strategy_name')} final value does not match equity curve")
        for metric in ["total_return", "cagr", "volatility", "max_drawdown", "turnover"]:
            value = strategy.get(metric)
            if value is not None and not math.isfinite(value):
                errors.append(f"{strategy.get('strategy_name')} metric {metric} is not finite")
    if not result.get("benchmark"):
        warnings.append("benchmark comparison unavailable")
    return BacktestValidationResult(passed=not errors, errors=errors, warnings=warnings)
