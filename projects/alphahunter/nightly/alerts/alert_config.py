"""Configuration helpers for M8 Smart Alerts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import NIGHTLY_DIR, resolve_path


DEFAULT_ALERT_CONFIG_PATH = NIGHTLY_DIR / "config" / "alert_config.example.json"


def load_alert_config(config_path: str | Path | None = None) -> dict[str, Any]:
    path = resolve_path(config_path or DEFAULT_ALERT_CONFIG_PATH)
    config = json.loads(path.read_text(encoding="utf-8"))
    config["_config_path"] = str(path)
    return config


def alerts_enabled(nightly_config: dict[str, Any], alert_config: dict[str, Any]) -> bool:
    return bool(nightly_config.get("use_smart_alerts", True)) and bool(alert_config.get("enabled", True))

