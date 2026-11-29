"""Configuration helpers for AlphaHunter local ops monitoring."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from projects.alphahunter.automation.automation_config import ALPHAHUNTER_DIR, resolve_path


OPS_DIR = ALPHAHUNTER_DIR / "ops"
DEFAULT_OPS_CONFIG_PATH = OPS_DIR / "config" / "ops_config.example.json"


def load_ops_config(config_path: str | Path | None = None) -> dict[str, Any]:
    path = resolve_path(config_path or DEFAULT_OPS_CONFIG_PATH)
    with path.open("r", encoding="utf-8") as handle:
        config = json.load(handle)
    config["_config_path"] = str(path)
    return config


def ops_enabled(automation_config: dict[str, Any], ops_config: dict[str, Any] | None = None) -> bool:
    auto_ops = automation_config.get("ops_monitoring", {})
    if auto_ops and auto_ops.get("enabled") is False:
        return False
    if ops_config is not None and ops_config.get("enabled") is False:
        return False
    return True


def output_paths(config: dict[str, Any]) -> dict[str, Path]:
    return {key: resolve_path(value) for key, value in config.get("output", {}).items() if isinstance(value, str) and key != "history_dir"}


def history_dir(config: dict[str, Any]) -> Path:
    path = resolve_path(config.get("output", {}).get("history_dir", "projects/alphahunter/output/ops/history"))
    path.mkdir(parents=True, exist_ok=True)
    return path


def lock_file_path(config: dict[str, Any]) -> Path:
    return resolve_path(config.get("lock", {}).get("lock_file", "projects/alphahunter/output/ops/locks/alphahunter.lock"))
