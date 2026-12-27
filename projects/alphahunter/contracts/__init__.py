"""Shared research contracts used by operational and phase packages."""

from .research_contracts import (
    CONTRACT_VERSION,
    normalize_score_record,
    normalize_signal_record,
    normalize_universe_record,
    validate_backtest_summary,
    validate_score_record,
    validate_signal_record,
    validate_universe_record,
)

__all__ = [
    "CONTRACT_VERSION",
    "normalize_score_record",
    "normalize_signal_record",
    "normalize_universe_record",
    "validate_backtest_summary",
    "validate_score_record",
    "validate_signal_record",
    "validate_universe_record",
]
