"""Runner integration for M15 directional signals."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import resolve_path
from .signal_config import load_signal_config
from .signal_engine import DirectionalSignalEngine


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def run_directional_signals(
    config_path: str | Path | None = None,
    *,
    nightly_config: dict[str, Any] | None = None,
    explicit_cli_opt_in: bool = False,
    disabled: bool = False,
    write_disabled: bool = False,
) -> dict[str, Any]:
    result = DirectionalSignalEngine(config_path).run(
        nightly_config=nightly_config,
        explicit_cli_opt_in=explicit_cli_opt_in,
        disabled=disabled,
        write_disabled=write_disabled,
    )
    config = load_signal_config(config_path)
    update_run_log(config, "success" if result.get("enabled") else "disabled", result.get("output_paths", {}), None, result.get("summary", {}))
    return result


def write_signal_error(config_path: str | Path | None, error: Exception) -> Path:
    config = load_signal_config(config_path)
    output = config.get("output", {})
    path = resolve_path(output.get("signals_json", "projects/alphahunter/output/nightly/directional_signals/latest_directional_signals.json"))
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": utc_now(),
        "enabled": True,
        "status": "failed",
        "errors": [f"{type(error).__name__}: {error}"],
        "summary": {
            "generated_at": utc_now(),
            "signal_system_name": config.get("signal_system_name", "alphahunter_m15_directional_signal_engine"),
            "enabled": True,
            "candidate_count": 0,
            "signal_counts": {},
            "errors": [f"{type(error).__name__}: {error}"],
        },
    }
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    update_run_log(config, "failed", {"signals_json": str(path)}, str(error), {})
    return path


def update_run_log(config: dict[str, Any], status: str, paths: dict[str, str], error: str | None, summary: dict[str, Any]) -> None:
    run_log_path = config.get("input_files", {}).get("run_log_json") or "projects/alphahunter/output/nightly/run_log.json"
    path = resolve_path(run_log_path)
    if not path.exists():
        return
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        payload = {}
    payload["directional_signals"] = {
        "status": status,
        "output_paths": paths,
        "summary": summary,
        "error": error,
    }
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
