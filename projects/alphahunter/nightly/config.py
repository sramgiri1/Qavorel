"""Configuration loading for the AlphaHunter nightly scanner MVP."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

NIGHTLY_DIR = Path(__file__).resolve().parent
ALPHAHUNTER_DIR = NIGHTLY_DIR.parent
REPO_ROOT = ALPHAHUNTER_DIR.parents[1]
DEFAULT_CONFIG_PATH = NIGHTLY_DIR / "config" / "nightly_config.example.json"


def resolve_path(path_value: str | Path) -> Path:
    path = Path(path_value)
    return path if path.is_absolute() else REPO_ROOT / path


def load_config(config_path: str | Path = DEFAULT_CONFIG_PATH) -> dict[str, Any]:
    path = resolve_path(config_path)
    with path.open("r", encoding="utf-8") as handle:
        config = json.load(handle)
    config["_config_path"] = str(path)
    universe_file = config.get("universe_file")
    fallback_universe_file = config.get("fallback_universe_file")
    if universe_file and fallback_universe_file and not resolve_path(universe_file).exists():
        config["_requested_universe_file"] = universe_file
        config["universe_file"] = fallback_universe_file
    return config


def output_dir(config: dict[str, Any]) -> Path:
    directory = resolve_path(config["output_dir"])
    directory.mkdir(parents=True, exist_ok=True)
    return directory
