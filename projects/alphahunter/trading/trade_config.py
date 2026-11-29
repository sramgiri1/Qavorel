"""Trading config derived from safe E*TRADE defaults."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from projects.alphahunter.broker.etrade.etrade_config import DEFAULT_ETRADE_CONFIG, load_etrade_config

DEFAULT_TRADE_CONFIG: dict[str, Any] = {
    "enabled": False,
    "allow_live_place": False,
    "kill_switch_enabled": True,
    "require_manual_confirmation": True,
    "allow_market_orders": False,
    "allow_options": False,
    "allow_short_selling": False,
    "limits": DEFAULT_ETRADE_CONFIG["limits"],
    "same_day_exit": DEFAULT_ETRADE_CONFIG["same_day_exit"],
    "trade_quality_gate": DEFAULT_ETRADE_CONFIG["trade_quality_gate"],
}


def load_trade_config(config_path: str | Path | None = None) -> dict[str, Any]:
    broker_config = load_etrade_config(config_path)
    return {
        **DEFAULT_TRADE_CONFIG,
        "enabled": bool(broker_config.get("enabled")),
        "environment": broker_config.get("environment", "sandbox"),
        "allow_live_place": bool(broker_config.get("allow_live_place")),
        "kill_switch_enabled": bool(broker_config.get("kill_switch_enabled", True)),
        "require_manual_confirmation": bool(broker_config.get("require_manual_confirmation", True)),
        "allow_market_orders": bool(broker_config.get("allow_market_orders", False)),
        "allow_options": bool(broker_config.get("allow_options", False)),
        "allow_short_selling": bool(broker_config.get("allow_short_selling", False)),
        "limits": broker_config.get("limits", DEFAULT_TRADE_CONFIG["limits"]),
        "same_day_exit": broker_config.get("same_day_exit", DEFAULT_TRADE_CONFIG["same_day_exit"]),
        "trade_quality_gate": broker_config.get("trade_quality_gate", DEFAULT_TRADE_CONFIG["trade_quality_gate"]),
    }

