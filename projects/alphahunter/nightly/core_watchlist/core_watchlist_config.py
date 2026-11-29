"""Configuration helpers for Core 50 watchlists."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import NIGHTLY_DIR, resolve_path

DEFAULT_CORE_WATCHLIST_CONFIG_PATH = NIGHTLY_DIR / "config" / "core_watchlist_config.example.json"


def load_core_watchlist_config(config_path: str | Path | None = None) -> dict[str, Any]:
    path = resolve_path(config_path or DEFAULT_CORE_WATCHLIST_CONFIG_PATH)
    config = json.loads(path.read_text(encoding="utf-8"))
    config["_config_path"] = str(path)
    return config


def core_watchlist_enabled(nightly_config: dict[str, Any], core_config: dict[str, Any], *, explicit: bool = False, disabled: bool = False) -> bool:
    if disabled:
        return False
    return bool(explicit or nightly_config.get("use_core_watchlist", False)) and bool(core_config.get("enabled", True))
