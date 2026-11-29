"""Configuration helpers for M14 news and catalyst lite."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import NIGHTLY_DIR, resolve_path


DEFAULT_NEWS_CONFIG_PATH = NIGHTLY_DIR / "config" / "news_config.example.json"
DEFAULT_CATALYST_RULES_PATH = NIGHTLY_DIR / "config" / "catalyst_rules.example.json"


def load_news_config(config_path: str | Path | None = None) -> dict[str, Any]:
    path = resolve_path(config_path or DEFAULT_NEWS_CONFIG_PATH)
    config = json.loads(path.read_text(encoding="utf-8"))
    config["_config_path"] = str(path)
    return config


def load_catalyst_rules(config_path: str | Path | None = None) -> dict[str, Any]:
    path = resolve_path(config_path or DEFAULT_CATALYST_RULES_PATH)
    rules = json.loads(path.read_text(encoding="utf-8"))
    rules["_config_path"] = str(path)
    return rules


def news_enabled(nightly_config: dict[str, Any], news_config: dict[str, Any]) -> bool:
    return bool(nightly_config.get("use_news_catalyst_lite", True)) and bool(news_config.get("enabled", True))

