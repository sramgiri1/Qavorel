"""Custom exceptions for AlphaHunter backtesting."""

from __future__ import annotations


class BacktestError(Exception):
    """Base exception for backtesting errors."""


class BacktestConfigurationError(BacktestError):
    """Raised when backtest configuration is invalid."""


class BacktestDataError(BacktestError):
    """Raised when fixture or file data is invalid."""


class BacktestValidationError(BacktestError):
    """Raised when result validation fails."""


class StrategyError(BacktestError):
    """Raised when a strategy cannot produce a valid selection."""
