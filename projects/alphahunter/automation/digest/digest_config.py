"""Configuration loading for the AlphaHunter email digest."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from projects.alphahunter.automation.automation_config import AUTOMATION_DIR, resolve_path


DEFAULT_DIGEST_CONFIG_PATH = AUTOMATION_DIR / "config" / "email_digest_config.example.json"


def load_digest_config(config_path: str | Path | None = None) -> dict[str, Any]:
    path = resolve_path(config_path or DEFAULT_DIGEST_CONFIG_PATH)
    with path.open("r", encoding="utf-8") as handle:
        config = json.load(handle)
    config["_config_path"] = str(path)
    return config


def digest_output_paths(config: dict[str, Any]) -> dict[str, Path]:
    output = config.get("output", {})
    return {key: resolve_path(value) for key, value in output.items() if isinstance(value, str)}


def is_digest_enabled(automation_config: dict[str, Any], digest_config: dict[str, Any] | None = None) -> bool:
    auto_digest = automation_config.get("email_digest", {})
    if auto_digest and auto_digest.get("enabled") is False:
        return False
    if digest_config is not None and digest_config.get("enabled") is False:
        return False
    return True
