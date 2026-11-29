"""Configuration loading for AlphaHunter evidence packages."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

EVIDENCE_DIR = Path(__file__).resolve().parent
ALPHAHUNTER_DIR = EVIDENCE_DIR.parent
REPO_ROOT = ALPHAHUNTER_DIR.parents[1]
DEFAULT_EVIDENCE_CONFIG_PATH = EVIDENCE_DIR / "config" / "evidence_config.example.json"
DEFAULT_EVIDENCE_RULES_PATH = EVIDENCE_DIR / "config" / "evidence_rules.json"
DEFAULT_CLAIM_TEMPLATES_PATH = EVIDENCE_DIR / "config" / "claim_templates.json"
DEFAULT_EVIDENCE_TYPE_DEFINITIONS_PATH = EVIDENCE_DIR / "config" / "evidence_type_definitions.json"


def resolve_path(path_value: str | Path) -> Path:
    path = Path(path_value)
    if path.is_absolute():
        return path
    return REPO_ROOT / path


def load_json(path: str | Path) -> Any:
    with resolve_path(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_evidence_config(path: str | Path = DEFAULT_EVIDENCE_CONFIG_PATH) -> dict[str, Any]:
    return load_json(path)


def load_evidence_rules(path: str | Path = DEFAULT_EVIDENCE_RULES_PATH) -> dict[str, Any]:
    return load_json(path)


def load_claim_templates(path: str | Path = DEFAULT_CLAIM_TEMPLATES_PATH) -> dict[str, str]:
    return load_json(path)


def load_evidence_type_definitions(path: str | Path = DEFAULT_EVIDENCE_TYPE_DEFINITIONS_PATH) -> dict[str, Any]:
    return load_json(path)

