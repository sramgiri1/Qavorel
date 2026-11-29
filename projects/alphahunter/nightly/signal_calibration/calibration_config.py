"""Configuration helpers for M17 directional signal calibration."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import resolve_path


DEFAULT_SIGNAL_CALIBRATION_CONFIG_PATH = Path("projects/alphahunter/nightly/config/directional_signal_calibration_config.example.json")


def load_signal_calibration_config(config_path: str | Path | None = None) -> dict[str, Any]:
    path = resolve_path(config_path or DEFAULT_SIGNAL_CALIBRATION_CONFIG_PATH)
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def calibration_v2_enabled(signal_config: dict[str, Any], calibration_config: dict[str, Any]) -> bool:
    calibration = signal_config.get("calibration_v2", {})
    return bool(calibration.get("enabled", True)) and bool(calibration.get("use_calibrated_decision_model", True)) and bool(calibration_config.get("enabled", True))


def calibration_config_path_from_signal_config(signal_config: dict[str, Any]) -> str | None:
    calibration = signal_config.get("calibration_v2", {})
    return calibration.get("config_file") if isinstance(calibration, dict) else None

