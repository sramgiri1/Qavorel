"""Configuration helpers for M15 directional signals."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand_migration import get_env

from ..config import NIGHTLY_DIR, resolve_path


DEFAULT_SIGNAL_CONFIG_PATH = NIGHTLY_DIR / "config" / "directional_signal_config.example.json"


def load_signal_config(config_path: str | Path | None = None) -> dict[str, Any]:
    path = resolve_path(config_path or DEFAULT_SIGNAL_CONFIG_PATH)
    config = json.loads(path.read_text(encoding="utf-8"))
    config["_config_path"] = str(path)
    from ..core_watchlist.analysis_universe import ensure_analysis_inputs

    return ensure_analysis_inputs(config)


def env_opt_in(config: dict[str, Any]) -> bool:
    env_name = str(config.get("environment_flag") or "ALPHAHUNTER_DIRECTIONAL_SIGNALS")
    return str(get_env(env_name, "")).strip().lower() in {"1", "true", "yes", "on"}


def directional_signals_enabled(
    nightly_config: dict[str, Any],
    signal_config: dict[str, Any],
    *,
    explicit_cli_opt_in: bool = False,
    disabled: bool = False,
) -> bool:
    if disabled or not bool(signal_config.get("enabled", True)):
        return False
    if not bool(signal_config.get("explicit_opt_in_required", True)):
        return bool(explicit_cli_opt_in or env_opt_in(signal_config) or nightly_config.get("use_directional_signals", False))
    return bool(explicit_cli_opt_in or env_opt_in(signal_config))
