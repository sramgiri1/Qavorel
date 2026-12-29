"""Configuration helpers for M19F research plan cards."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import resolve_path


DEFAULT_RESEARCH_PLAN_CONFIG_PATH = Path("projects/alphahunter/nightly/config/research_plan_config.example.json")


def load_research_plan_config(config_path: str | Path | None = None) -> dict[str, Any]:
    path = resolve_path(config_path or DEFAULT_RESEARCH_PLAN_CONFIG_PATH)
    with path.open("r", encoding="utf-8") as handle:
        config = json.load(handle)
    from ..core_watchlist.analysis_universe import ensure_analysis_inputs

    return ensure_analysis_inputs(config)


def research_plans_enabled(nightly_config: dict[str, Any], research_plan_config: dict[str, Any]) -> bool:
    return bool(nightly_config.get("use_research_plans", True)) and bool(research_plan_config.get("enabled", True))

