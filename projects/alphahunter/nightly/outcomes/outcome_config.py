"""Configuration helpers for M6 outcome tracking."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import NIGHTLY_DIR, resolve_path


DEFAULT_OUTCOME_CONFIG_PATH = NIGHTLY_DIR / "config" / "outcome_config.example.json"


def load_outcome_config(config_path: str | Path | None = None) -> dict[str, Any]:
    path = resolve_path(config_path or DEFAULT_OUTCOME_CONFIG_PATH)
    config = json.loads(path.read_text(encoding="utf-8"))
    config["_config_path"] = str(path)
    return config


def outcome_enabled(nightly_config: dict[str, Any], outcome_config: dict[str, Any]) -> bool:
    return bool(nightly_config.get("use_outcome_tracking", True)) and bool(outcome_config.get("enabled", True))

