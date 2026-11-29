"""Slippage model for simulated executions."""

from __future__ import annotations


def apply_slippage_to_price(price: float, bps: float, action: str) -> float:
    multiplier = 1 + bps / 10000.0 if action in {"open", "increase"} else 1 - bps / 10000.0
    return price * multiplier


def default_slippage_bps(config: dict | None = None) -> float:
    if config is None:
        return 10.0
    return float(config.get("slippage_bps", 10.0))
