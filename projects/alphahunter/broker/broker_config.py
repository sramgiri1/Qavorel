"""Generic broker config helpers."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand_migration import get_env


def env_bool(name: str, default: bool = False) -> bool:
    value = get_env(name)
    if value is None:
        return default
    return str(value).strip().lower() in {"1", "true", "yes", "y", "on"}


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def load_json_config(path: str | Path | None, default: dict[str, Any]) -> dict[str, Any]:
    if not path:
        return dict(default)
    cfg_path = Path(path)
    if not cfg_path.exists():
        return dict(default)
    payload = json.loads(cfg_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        return dict(default)
    return deep_merge(default, payload)
