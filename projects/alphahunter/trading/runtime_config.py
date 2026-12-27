"""Resolve explicit local configs for broker and trading runtime paths."""

from __future__ import annotations

from pathlib import Path

from projects.alphahunter.branding.brand_migration import get_env
from projects.alphahunter.broker.etrade.etrade_config import MissingBrokerConfigError

AUTOMATION_EXAMPLE_CONFIG_PATH = Path("projects/alphahunter/automation/config/automation_config.example.json")
AUTOMATION_LOCAL_CONFIG_PATH = Path("projects/alphahunter/automation/config/automation_config.json")


def resolve_trading_automation_config_path(path: str | Path | None = None) -> Path:
    if path:
        resolved = Path(path)
        if resolved.exists():
            return resolved
        raise MissingBrokerConfigError(
            f"Trading automation config not found at {resolved}. Copy {AUTOMATION_EXAMPLE_CONFIG_PATH} "
            f"to {AUTOMATION_LOCAL_CONFIG_PATH} or pass --config with an explicit local file."
        )
    env_path = get_env("ALPHAHUNTER_AUTOMATION_CONFIG")
    if env_path:
        resolved = Path(env_path)
        if resolved.exists():
            return resolved
        raise MissingBrokerConfigError(
            f"QAVOREL_AUTOMATION_CONFIG/ALPHAHUNTER_AUTOMATION_CONFIG points to missing file {resolved}."
        )
    if AUTOMATION_LOCAL_CONFIG_PATH.exists():
        return AUTOMATION_LOCAL_CONFIG_PATH
    raise MissingBrokerConfigError(
        f"Trading runtime requires an explicit local automation config. Copy {AUTOMATION_EXAMPLE_CONFIG_PATH} "
        f"to {AUTOMATION_LOCAL_CONFIG_PATH} or set QAVOREL_AUTOMATION_CONFIG. Example JSON files are templates only."
    )
