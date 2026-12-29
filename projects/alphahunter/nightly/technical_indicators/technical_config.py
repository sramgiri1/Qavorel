"""Configuration helpers for M18 technical indicators."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import resolve_path


DEFAULT_TECHNICAL_CONFIG_PATH = Path("projects/alphahunter/nightly/config/technical_indicator_config.example.json")


def load_technical_config(config_path: str | Path | None = None) -> dict[str, Any]:
    path = resolve_path(config_path or DEFAULT_TECHNICAL_CONFIG_PATH)
    with path.open("r", encoding="utf-8") as handle:
        config = json.load(handle)
    from ..core_watchlist.analysis_universe import ensure_analysis_inputs

    return ensure_analysis_inputs(config)


def technical_indicators_enabled(nightly_config: dict[str, Any], technical_config: dict[str, Any]) -> bool:
    return bool(nightly_config.get("use_technical_indicators", True)) and bool(technical_config.get("enabled", True))

