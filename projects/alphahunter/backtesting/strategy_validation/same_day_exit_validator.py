"""Validate same-day exit rule compliance in simulations."""

from __future__ import annotations


def same_day_exit_violations(trades: list[dict]) -> list[dict]:
    return [trade for trade in trades if trade.get("entry_date") and trade.get("entry_date") == trade.get("exit_date") and not trade.get("emergency_exit")]

