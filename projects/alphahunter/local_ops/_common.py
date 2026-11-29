"""Shared helpers for Qavorel local production checks."""

from __future__ import annotations

import json
import os
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from projects.alphahunter.branding.brand_migration import get_env


REPO_ROOT = Path(__file__).resolve().parents[3]
ALPHAHUNTER_DIR = REPO_ROOT / "projects" / "alphahunter"
LOCAL_OPS_OUTPUT_DIR = ALPHAHUNTER_DIR / "output" / "local_ops"


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def resolve_path(path_value: str | Path) -> Path:
    path = Path(path_value)
    return path if path.is_absolute() else REPO_ROOT / path


def ensure_output_dir() -> Path:
    LOCAL_OPS_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    return LOCAL_OPS_OUTPUT_DIR


def write_json(path: str | Path, payload: Any) -> Path:
    path = resolve_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def write_markdown(path: str | Path, text: str) -> Path:
    path = resolve_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def read_json(path_value: str | Path, default: Any = None) -> Any:
    path = resolve_path(path_value)
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return default


def file_status(path_value: str | Path, *, min_size: int = 1, stale_hours: float | None = None) -> dict[str, Any]:
    path = resolve_path(path_value)
    now = datetime.now(timezone.utc)
    if not path.exists():
        return {"path": str(path), "exists": False, "size_bytes": 0, "modified_at": None, "age_hours": None, "stale": True}
    stat = path.stat()
    modified = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc)
    age_hours = (now - modified).total_seconds() / 3600
    stale = stat.st_size < min_size
    if stale_hours is not None and age_hours > stale_hours:
        stale = True
    return {
        "path": str(path),
        "exists": True,
        "size_bytes": stat.st_size,
        "modified_at": modified.replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "age_hours": round(age_hours, 3),
        "stale": stale,
    }


def env_presence(keys: list[str]) -> dict[str, str]:
    return {key: "present" if get_env(key) else "missing" for key in keys}


def load_dotenv_status() -> dict[str, Any]:
    env_paths = [REPO_ROOT / ".env", Path.cwd() / ".env", ALPHAHUNTER_DIR / ".env"]
    existing = []
    for path in env_paths:
        if path.exists() and str(path) not in existing:
            existing.append(str(path))
    return {"exists": bool(existing), "paths": existing}


def run_subprocess(command: list[str], *, timeout_seconds: int = 120, env: dict[str, str] | None = None) -> dict[str, Any]:
    started = datetime.now(timezone.utc)
    try:
        completed = subprocess.run(
            command,
            cwd=str(REPO_ROOT),
            env=env,
            text=True,
            capture_output=True,
            timeout=timeout_seconds,
            check=False,
        )
        return {
            "command": command,
            "success": completed.returncode == 0,
            "exit_code": completed.returncode,
            "duration_seconds": round((datetime.now(timezone.utc) - started).total_seconds(), 3),
            "stdout_tail": _tail(completed.stdout),
            "stderr_tail": _tail(completed.stderr),
        }
    except subprocess.TimeoutExpired as exc:
        return {
            "command": command,
            "success": False,
            "exit_code": None,
            "duration_seconds": timeout_seconds,
            "stdout_tail": _tail(exc.stdout or ""),
            "stderr_tail": "command timed out",
        }


def default_command_runner(command: list[str], timeout_seconds: int = 120, env: dict[str, str] | None = None) -> dict[str, Any]:
    return run_subprocess(command, timeout_seconds=timeout_seconds, env=env)


CommandRunner = Callable[[list[str], int, Optional[dict[str, str]]], dict[str, Any]]


def python_command(*args: str) -> list[str]:
    return [sys.executable, *args]


def platform_status() -> dict[str, Any]:
    return {"system": platform.system(), "is_macos": platform.system() == "Darwin"}


def secret_value_detected(text: str) -> bool:
    lowered = text.lower()
    suspicious_literals = ["fake-secret", "real-secret", "actual-secret", "smtp_password=", "api_key="]
    if any(item in lowered for item in suspicious_literals):
        return True
    return False


def secret_values_from_env() -> list[str]:
    keys = [
        "QAVOREL_FMP_API_KEY",
        "QAVOREL_FINNHUB_API_KEY",
        "QAVOREL_POLYGON_API_KEY",
        "QAVOREL_SMTP_PASSWORD",
        "ALPHAHUNTER_FMP_API_KEY",
        "ALPHAHUNTER_FINNHUB_API_KEY",
        "ALPHAHUNTER_POLYGON_API_KEY",
        "ALPHAHUNTER_SMTP_PASSWORD",
    ]
    return [value for key in keys if (value := os.environ.get(key)) and len(value) >= 6]


def contains_env_secret_value(text: str) -> bool:
    return any(value in text for value in secret_values_from_env())


def status_from_errors(warnings: list[str], errors: list[str]) -> str:
    if errors:
        return "failed"
    if warnings:
        return "passed_with_warnings"
    return "passed"


def _tail(text: str, limit: int = 1600) -> str:
    text = text or ""
    return text[-limit:]
