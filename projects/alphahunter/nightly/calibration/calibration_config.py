"""Calibration config loading."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import NIGHTLY_DIR, resolve_path

DEFAULT_CALIBRATION_CONFIG_PATH = NIGHTLY_DIR / "config" / "calibration_config.example.json"


def load_calibration_config(path: str | Path | None = None) -> dict[str, Any]:
    config_path = resolve_path(path or DEFAULT_CALIBRATION_CONFIG_PATH)
    with config_path.open("r", encoding="utf-8") as handle:
        config = json.load(handle)
    config["_calibration_config_path"] = str(config_path)
    return config


def calibration_enabled(nightly_config: dict[str, Any], calibration_config: dict[str, Any] | None) -> bool:
    if nightly_config.get("use_calibration") is False:
        return False
    return bool((calibration_config or {}).get("enabled", True))

