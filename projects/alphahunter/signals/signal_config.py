"""Signal config and definition loading."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from signal_types import SignalDefinition

SIGNALS_DIR = Path(__file__).resolve().parent
ALPHAHUNTER_DIR = SIGNALS_DIR.parent
REPO_ROOT = ALPHAHUNTER_DIR.parents[1]
DEFAULT_SIGNAL_CONFIG_PATH = SIGNALS_DIR / "config" / "signal_config.example.json"
DEFAULT_SIGNAL_DEFINITIONS_PATH = SIGNALS_DIR / "config" / "signal_definitions.json"


def resolve_path(path_value: str | Path) -> Path:
    path = Path(path_value)
    if path.is_absolute():
        return path
    return REPO_ROOT / path


def load_json(path: str | Path) -> Any:
    with resolve_path(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_signal_config(path: str | Path = DEFAULT_SIGNAL_CONFIG_PATH) -> dict[str, Any]:
    return load_json(path)


def load_signal_definitions(path: str | Path = DEFAULT_SIGNAL_DEFINITIONS_PATH) -> dict[str, SignalDefinition]:
    data = load_json(path)
    definitions = {}
    for item in data:
        definition = SignalDefinition(**item)
        definitions[definition.signal_name] = definition
    return definitions


def signal_config_to_dict(config: dict[str, Any]) -> dict[str, Any]:
    return dict(config)
