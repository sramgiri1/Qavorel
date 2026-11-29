"""Local setup checks for AlphaHunter daily use."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

from ._common import ALPHAHUNTER_DIR, REPO_ROOT, env_presence, file_status, load_dotenv_status, platform_status, resolve_path, status_from_errors, utc_now


REQUIRED_DIRS = [
    "projects/alphahunter/nightly",
    "projects/alphahunter/automation",
    "projects/alphahunter/ops",
    "projects/alphahunter/output/nightly",
    "projects/alphahunter/output/automation",
    "projects/alphahunter/output/ops",
]

REQUIRED_CONFIGS = [
    "projects/alphahunter/nightly/config/nightly_config.example.json",
    "projects/alphahunter/nightly/config/provider_config.example.json",
    "projects/alphahunter/automation/config/automation_config.example.json",
    "projects/alphahunter/automation/config/email_digest_config.example.json",
    "projects/alphahunter/ops/config/ops_config.example.json",
    "projects/alphahunter/nightly/config/directional_signal_config.example.json",
    "projects/alphahunter/nightly/config/directional_signal_calibration_config.example.json",
    "projects/alphahunter/nightly/config/freshness_config.example.json",
    "projects/alphahunter/nightly/config/sector_watchlist_config.example.json",
]

SCRIPTS = [
    "scripts/alphahunter_validate.sh",
    "scripts/alphahunter_run_now.sh",
    "scripts/alphahunter_preview_email.sh",
    "scripts/alphahunter_test_email.sh",
    "scripts/alphahunter_health.sh",
    "scripts/alphahunter_backtest_only.sh",
    "scripts/alphahunter_signals_only.sh",
]


def run_setup_check() -> dict[str, Any]:
    warnings: list[str] = []
    errors: list[str] = []
    directories = {path: resolve_path(path).is_dir() for path in REQUIRED_DIRS}
    configs = {path: resolve_path(path).is_file() for path in REQUIRED_CONFIGS}
    scripts = {}
    for script in SCRIPTS:
        path = resolve_path(script)
        scripts[script] = {"exists": path.exists(), "executable": os.access(path, os.X_OK)}
    dotenv = load_dotenv_status()
    gitignore = resolve_path(".gitignore")
    gitignore_text = gitignore.read_text(encoding="utf-8") if gitignore.exists() else ""
    env_ignored = ".env" in gitignore_text and "*.env" in gitignore_text

    for path, ok in directories.items():
        if not ok:
            errors.append(f"missing required directory: {path}")
    for path, ok in configs.items():
        if not ok:
            errors.append(f"missing required config: {path}")
    for script, info in scripts.items():
        if not info["exists"]:
            warnings.append(f"missing helper script: {script}")
        elif not info["executable"]:
            warnings.append(f"helper script is not executable: {script}")
    if not dotenv["exists"]:
        warnings.append(".env is missing; provider/email env vars may need to come from the OS")
    if not resolve_path(".env.example").exists():
        warnings.append(".env.example is missing")
    if not env_ignored:
        errors.append(".gitignore does not protect .env files")

    output_dir = resolve_path("projects/alphahunter/output/local_ops")
    output_dir.mkdir(parents=True, exist_ok=True)
    writable = os.access(output_dir, os.W_OK)
    if not writable:
        errors.append("local_ops output directory is not writable")

    return {
        "generated_at": utc_now(),
        "status": status_from_errors(warnings, errors),
        "python_executable": sys.executable,
        "repo_root": str(REPO_ROOT),
        "alphahunter_dir": str(ALPHAHUNTER_DIR),
        "platform": platform_status(),
        "directories": directories,
        "configs": configs,
        "scripts": scripts,
        "dotenv": dotenv,
        "env_presence": env_presence(["ALPHAHUNTER_FMP_API_KEY", "ALPHAHUNTER_EMAIL_TO", "ALPHAHUNTER_SMTP_PASSWORD"]),
        "gitignore_env_protected": env_ignored,
        "output_dir": file_status(output_dir, min_size=0),
        "warnings": warnings,
        "errors": errors,
    }
