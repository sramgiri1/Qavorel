"""Safe environment loading for Qavorel provider credentials."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Iterable

from projects.alphahunter.branding.brand_migration import get_env as brand_get_env
from projects.alphahunter.branding.brand_migration import qavorel_env_name

from ..config import ALPHAHUNTER_DIR, REPO_ROOT

PROVIDER_ENV_NAMES = (
    "ALPHAHUNTER_FMP_API_KEY",
    "ALPHAHUNTER_FINNHUB_API_KEY",
    "ALPHAHUNTER_POLYGON_API_KEY",
)


def candidate_env_paths(cwd: str | Path | None = None) -> list[Path]:
    """Return local .env paths in deterministic load order.

    Later paths do not override already populated variables, so OS environment
    variables and earlier files remain authoritative.
    """

    cwd_path = Path(cwd or Path.cwd()).resolve()
    paths = [
        REPO_ROOT / ".env",
        cwd_path / ".env",
        ALPHAHUNTER_DIR / ".env",
    ]
    seen: set[Path] = set()
    unique: list[Path] = []
    for path in paths:
        resolved = path.resolve()
        if resolved not in seen:
            unique.append(resolved)
            seen.add(resolved)
    return unique


def load_provider_env(env_names: Iterable[str] = PROVIDER_ENV_NAMES, *, cwd: str | Path | None = None) -> dict[str, str]:
    """Load provider env vars from OS and local .env files without printing secrets."""

    names = tuple(env_names)
    existing = {name for name in names if brand_get_env(name)}
    _load_dotenv_files(candidate_env_paths(cwd))
    for name in names:
        value = brand_get_env(name)
        if value is not None:
            # Keep legacy env names populated for existing provider classes while
            # still letting QAVOREL_* override ALPHAHUNTER_*.
            os.environ[name] = value
            q_name = qavorel_env_name(name)
            os.environ.setdefault(q_name, value)
    return {name: env_status(name) for name in names}


def get_env(name: str, default: str | None = None) -> str | None:
    load_provider_env((name,))
    return brand_get_env(name, default)


def env_status(name: str) -> str:
    value = brand_get_env(name)
    if not value:
        return "missing"
    if any(chunk in value.lower() for chunk in ("your_", "example", "placeholder")):
        return "invalid format"
    return "present"


def parse_env_file(path: str | Path) -> dict[str, str]:
    parsed: dict[str, str] = {}
    text = Path(path).read_text(encoding="utf-8")
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if not key:
            continue
        parsed[key] = _clean_env_value(value.strip())
    return parsed


def _load_dotenv_files(paths: list[Path]) -> None:
    try:
        from dotenv import load_dotenv  # type: ignore
    except Exception:
        for path in paths:
            if not path.exists():
                continue
            for key, value in parse_env_file(path).items():
                os.environ.setdefault(key, value)
        return

    for path in paths:
        if path.exists():
            load_dotenv(path, override=False)


def _clean_env_value(value: str) -> str:
    if not value:
        return ""
    if value[0] in {"'", '"'} and value[-1:] == value[0]:
        value = value[1:-1]
    return value
