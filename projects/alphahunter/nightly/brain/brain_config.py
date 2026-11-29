"""Brain v2 configuration loading."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import NIGHTLY_DIR, resolve_path

DEFAULT_BRAIN_CONFIG_PATH = NIGHTLY_DIR / "config" / "brain_config.example.json"


def load_brain_config(path: str | Path | None = None) -> dict[str, Any]:
    config_path = resolve_path(path or DEFAULT_BRAIN_CONFIG_PATH)
    with config_path.open("r", encoding="utf-8") as handle:
        config = json.load(handle)
    config["_brain_config_path"] = str(config_path)
    return config


def brain_enabled(nightly_config: dict[str, Any], brain_config: dict[str, Any] | None) -> bool:
    if nightly_config.get("use_brain_v2") is False:
        return False
    return bool((brain_config or {}).get("enabled", True))

