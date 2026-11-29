"""Backtest validation defaults for trade readiness."""

from __future__ import annotations

DEFAULT_STRATEGY_VALIDATION_CONFIG = {
    "minimum_completed_trades": 30,
    "require_positive_expectancy": True,
    "max_drawdown_threshold": 0.2,
    "slippage_bps": 5,
    "transaction_cost": 0.0,
    "max_positions": 5,
    "max_daily_entries": 1,
}

