"""Local Finnhub paper-trading configuration.

Risk caps stay at the existing sandbox defaults: $500 per order, $1,000 per day,
and 5 new positions per day. This module never loads E*TRADE credentials.
"""

from __future__ import annotations

import os
from typing import Any

from projects.alphahunter.trading.finnhub_quote_client import DEFAULT_FINNHUB_MAX_QUOTE_AGE_SECONDS
from projects.alphahunter.trading.trade_config import DEFAULT_TRADE_CONFIG

DEFAULT_SLIPPAGE_BPS = 10.0
ENV_SLIPPAGE_BPS = "QAVOREL_FINNHUB_PAPER_SLIPPAGE_BPS"
ENV_MAX_QUOTE_AGE = "QAVOREL_FINNHUB_PAPER_MAX_QUOTE_AGE_SECONDS"


def load_finnhub_paper_config(overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    limits = dict(DEFAULT_TRADE_CONFIG.get("limits") or {})
    limits["sandbox_max_new_positions_per_day"] = int(limits.get("sandbox_max_new_positions_per_day") or 5)
    limits["max_single_order_notional"] = float(limits.get("max_single_order_notional") or 500)
    limits["max_daily_order_notional"] = float(limits.get("max_daily_order_notional") or 1000)
    config = {
        "mode": "finnhub_paper",
        "broker": "none",
        "environment": "finnhub_paper",
        "limits": limits,
        "same_day_exit": dict(DEFAULT_TRADE_CONFIG.get("same_day_exit") or {}),
        "trade_quality_gate": dict(DEFAULT_TRADE_CONFIG.get("trade_quality_gate") or {}),
        "max_quote_age_seconds": _float_env(ENV_MAX_QUOTE_AGE, DEFAULT_FINNHUB_MAX_QUOTE_AGE_SECONDS),
        "slippage_bps": _float_env(ENV_SLIPPAGE_BPS, DEFAULT_SLIPPAGE_BPS),
        "allow_live_place": False,
        "allow_sandbox_place": False,
        "etrade_required": False,
        "email_required": False,
    }
    if overrides:
        if overrides.get("slippage_bps") not in {None, ""}:
            config["slippage_bps"] = float(overrides["slippage_bps"])
        if overrides.get("max_quote_age_seconds") not in {None, ""}:
            config["max_quote_age_seconds"] = float(overrides["max_quote_age_seconds"])
        if isinstance(overrides.get("limits"), dict):
            merged = dict(config["limits"])
            merged.update(overrides["limits"])
            # Never raise the documented paper/sandbox caps from this mode.
            merged["max_single_order_notional"] = min(float(merged.get("max_single_order_notional") or 500), 500.0)
            merged["max_daily_order_notional"] = min(float(merged.get("max_daily_order_notional") or 1000), 1000.0)
            merged["sandbox_max_new_positions_per_day"] = min(int(merged.get("sandbox_max_new_positions_per_day") or 5), 5)
            config["limits"] = merged
    return config


def apply_slippage(price: float, *, side: str, slippage_bps: float) -> float:
    bps = max(0.0, float(slippage_bps or 0.0))
    factor = bps / 10000.0
    if str(side).upper() == "SELL":
        filled = float(price) * (1.0 - factor)
    else:
        filled = float(price) * (1.0 + factor)
    return round(filled, 4)


def _float_env(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw in {None, ""}:
        return float(default)
    try:
        return float(raw)
    except ValueError:
        return float(default)
