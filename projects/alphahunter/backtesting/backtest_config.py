"""Configuration loading for AlphaHunter backtesting."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

BACKTESTING_DIR = Path(__file__).resolve().parent
ALPHAHUNTER_DIR = BACKTESTING_DIR.parent
REPO_ROOT = ALPHAHUNTER_DIR.parents[1]
DEFAULT_BACKTEST_CONFIG_PATH = BACKTESTING_DIR / "config" / "backtest_config.example.json"
DEFAULT_STRATEGY_DEFINITIONS_PATH = BACKTESTING_DIR / "config" / "strategy_definitions.json"


def resolve_path(path_value: str | Path) -> Path:
    path = Path(path_value)
    return path if path.is_absolute() else REPO_ROOT / path


def load_json(path: str | Path) -> Any:
    with resolve_path(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_backtest_config(path: str | Path = DEFAULT_BACKTEST_CONFIG_PATH) -> dict[str, Any]:
    return load_json(path)


def load_strategy_definitions(path: str | Path = DEFAULT_STRATEGY_DEFINITIONS_PATH) -> dict[str, Any]:
    return load_json(path)
