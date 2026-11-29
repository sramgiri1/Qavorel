"""Configuration helpers for data freshness checks."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import resolve_path


DEFAULT_FRESHNESS_CONFIG_PATH = Path("projects/alphahunter/nightly/config/freshness_config.example.json")


def load_freshness_config(config_path: str | Path | None = None) -> dict[str, Any]:
    path = resolve_path(config_path or DEFAULT_FRESHNESS_CONFIG_PATH)
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def freshness_enabled(nightly_config: dict[str, Any], freshness_config: dict[str, Any]) -> bool:
    return bool(nightly_config.get("use_freshness_checks", True)) and bool(freshness_config.get("enabled", True))

