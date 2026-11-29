"""Config loading for AlphaHunter pre-market automation."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

AUTOMATION_DIR = Path(__file__).resolve().parent
ALPHAHUNTER_DIR = AUTOMATION_DIR.parent
REPO_ROOT = ALPHAHUNTER_DIR.parents[1]
DEFAULT_CONFIG_PATH = AUTOMATION_DIR / "config" / "automation_config.example.json"


def resolve_path(path_value: str | Path) -> Path:
    path = Path(path_value)
    return path if path.is_absolute() else REPO_ROOT / path


def load_config(config_path: str | Path = DEFAULT_CONFIG_PATH) -> dict[str, Any]:
    path = resolve_path(config_path)
    with path.open("r", encoding="utf-8") as handle:
        config = json.load(handle)
    config["_config_path"] = str(path)
    return config


def automation_output_dir(config: dict[str, Any]) -> Path:
    path = resolve_path(config["automation_output_dir"])
    path.mkdir(parents=True, exist_ok=True)
    return path

