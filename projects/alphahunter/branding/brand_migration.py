"""Qavorel environment-variable compatibility helpers."""

from __future__ import annotations

import os
from typing import Any


def qavorel_env_name(legacy_name: str) -> str:
    if legacy_name.startswith("ALPHAHUNTER_"):
        return "QAVOREL_" + legacy_name[len("ALPHAHUNTER_") :]
    return legacy_name


def get_env(legacy_name: str, default: str | None = None, warnings: list[str] | None = None) -> str | None:
    q_name = qavorel_env_name(legacy_name)
    q_value = os.environ.get(q_name)
    legacy_value = os.environ.get(legacy_name)
    if q_value is not None:
        if legacy_value is not None and legacy_value != q_value and warnings is not None:
            warnings.append(f"Both {q_name} and legacy {legacy_name} are set; {q_name} was used.")
        return q_value
    if legacy_value is not None:
        return legacy_value
    return default


def env_bool(legacy_name: str, default: bool = False, warnings: list[str] | None = None) -> bool:
    value = get_env(legacy_name, None, warnings)
    if value is None:
        return default
    return str(value).strip().lower() in {"1", "true", "yes", "y", "on"}


def alias_env_for_config(config: dict[str, Any], email_config: dict[str, Any] | None = None) -> dict[str, str]:
    email = email_config or config.get("email", {})
    mapping = {}
    for key in ("recipient_env", "sender_env", "smtp_host_env", "smtp_port_env", "smtp_username_env", "smtp_password_env"):
        legacy = email.get(key)
        if isinstance(legacy, str) and legacy.startswith("ALPHAHUNTER_"):
            mapping[key] = qavorel_env_name(legacy)
    return mapping

