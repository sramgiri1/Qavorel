"""Configuration helpers for S&P 500 movers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import NIGHTLY_DIR, resolve_path


DEFAULT_SP500_MOVERS_CONFIG_PATH = NIGHTLY_DIR / "config" / "smart_nightly_config.example.json"


def load_sp500_movers_config(config_path: str | Path | None = None) -> dict[str, Any]:
    path = resolve_path(config_path or DEFAULT_SP500_MOVERS_CONFIG_PATH)
    config = json.loads(path.read_text(encoding="utf-8"))
    config["_config_path"] = str(path)
    return config

