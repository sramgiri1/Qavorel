"""Scoring config and definition loading."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from scoring_types import ComponentDefinition

SCORING_DIR = Path(__file__).resolve().parent
ALPHAHUNTER_DIR = SCORING_DIR.parent
REPO_ROOT = ALPHAHUNTER_DIR.parents[1]
DEFAULT_SCORING_CONFIG_PATH = SCORING_DIR / "config" / "scoring_config.example.json"
DEFAULT_COMPONENT_DEFINITIONS_PATH = SCORING_DIR / "config" / "component_definitions.json"
DEFAULT_INDUSTRY_TAILWIND_RULES_PATH = SCORING_DIR / "config" / "industry_tailwind_rules.json"


def resolve_path(path_value: str | Path) -> Path:
    path = Path(path_value)
    if path.is_absolute():
        return path
    return REPO_ROOT / path


def load_json(path: str | Path) -> Any:
    with resolve_path(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_scoring_config(path: str | Path = DEFAULT_SCORING_CONFIG_PATH) -> dict[str, Any]:
    return load_json(path)


def load_component_definitions(
    path: str | Path = DEFAULT_COMPONENT_DEFINITIONS_PATH,
) -> dict[str, ComponentDefinition]:
    data = load_json(path)
    return {
        item["component_name"]: ComponentDefinition(**item)
        for item in data
    }


def load_industry_tailwind_rules(path: str | Path = DEFAULT_INDUSTRY_TAILWIND_RULES_PATH) -> dict[str, Any]:
    return load_json(path)

