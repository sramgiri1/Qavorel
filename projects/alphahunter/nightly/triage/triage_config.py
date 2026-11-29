"""Configuration helpers for M7 watchlist triage."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import NIGHTLY_DIR, resolve_path


DEFAULT_TRIAGE_CONFIG_PATH = NIGHTLY_DIR / "config" / "triage_config.example.json"


def load_triage_config(config_path: str | Path | None = None) -> dict[str, Any]:
    path = resolve_path(config_path or DEFAULT_TRIAGE_CONFIG_PATH)
    config = json.loads(path.read_text(encoding="utf-8"))
    config["_config_path"] = str(path)
    return config


def triage_enabled(nightly_config: dict[str, Any], triage_config: dict[str, Any]) -> bool:
    return bool(nightly_config.get("use_watchlist_triage", True)) and bool(triage_config.get("enabled", True))

