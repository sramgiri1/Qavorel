"""Configuration helpers for M9 universe expansion."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import NIGHTLY_DIR, resolve_path


DEFAULT_UNIVERSE_CONFIG_PATH = NIGHTLY_DIR / "config" / "universe_config.example.json"


def load_universe_config(config_path: str | Path | None = None) -> dict[str, Any]:
    path = resolve_path(config_path or DEFAULT_UNIVERSE_CONFIG_PATH)
    config = json.loads(path.read_text(encoding="utf-8"))
    config["_config_path"] = str(path)
    return config


def load_universe_rules(config: dict[str, Any]) -> dict[str, Any]:
    path = resolve_path(config["input_files"]["universe_rules_json"])
    return json.loads(path.read_text(encoding="utf-8"))


def m9_universe_enabled(nightly_config: dict[str, Any], universe_config: dict[str, Any]) -> bool:
    return bool(nightly_config.get("use_m9_universe", True)) and bool(universe_config.get("enabled", True))

