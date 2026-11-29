"""Configuration helpers for the Emerging Leaders engine."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import resolve_path


DEFAULT_CONFIG_PATH = "projects/alphahunter/nightly/config/emerging_leaders_config.example.json"


def load_emerging_config(config_path: str | Path | None = None) -> dict[str, Any]:
    path = resolve_path(config_path or DEFAULT_CONFIG_PATH)
    with path.open("r", encoding="utf-8") as handle:
        config = json.load(handle)
    config["_config_path"] = str(path)
    return config


def emerging_enabled(config: dict[str, Any] | None = None, *, disabled: bool = False) -> bool:
    if disabled:
        return False
    if config is None:
        config = load_emerging_config()
    return bool(config.get("enabled", True))
