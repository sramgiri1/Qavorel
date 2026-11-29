"""Configuration helpers for M11 lightweight backtests."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import NIGHTLY_DIR, resolve_path

DEFAULT_BACKTEST_CONFIG_PATH = NIGHTLY_DIR / "config" / "lightweight_backtest_config.example.json"


def load_backtest_config(path: str | Path | None = None) -> dict[str, Any]:
    config_path = resolve_path(path or DEFAULT_BACKTEST_CONFIG_PATH)
    with config_path.open("r", encoding="utf-8") as handle:
        config = json.load(handle)
    config["_config_path"] = str(config_path)
    return config


def backtest_enabled(nightly_config: dict[str, Any], backtest_config: dict[str, Any]) -> bool:
    return bool(nightly_config.get("use_lightweight_backtest", True) and backtest_config.get("enabled", True))
