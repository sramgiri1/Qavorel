"""Configuration helpers for sector watchlists."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import resolve_path


DEFAULT_SECTOR_WATCHLIST_CONFIG_PATH = Path("projects/alphahunter/nightly/config/sector_watchlist_config.example.json")


def load_sector_watchlist_config(config_path: str | Path | None = None) -> dict[str, Any]:
    path = resolve_path(config_path or DEFAULT_SECTOR_WATCHLIST_CONFIG_PATH)
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def sector_watchlists_enabled(nightly_config: dict[str, Any], sector_config: dict[str, Any]) -> bool:
    return bool(nightly_config.get("use_sector_watchlists", True)) and bool(sector_config.get("enabled", True))

