"""Configuration helpers for M19 technical performance tracking."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import resolve_path


DEFAULT_TECHNICAL_PERFORMANCE_CONFIG_PATH = Path("projects/alphahunter/nightly/config/technical_performance_config.example.json")


def load_technical_performance_config(config_path: str | Path | None = None) -> dict[str, Any]:
    path = resolve_path(config_path or DEFAULT_TECHNICAL_PERFORMANCE_CONFIG_PATH)
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def technical_performance_enabled(nightly_config: dict[str, Any], performance_config: dict[str, Any]) -> bool:
    return bool(nightly_config.get("use_technical_performance_tracking", True)) and bool(performance_config.get("enabled", True))
