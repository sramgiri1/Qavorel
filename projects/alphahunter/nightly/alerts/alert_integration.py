"""Runner integration for M8 Smart Alerts."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import resolve_path
from .alert_config import load_alert_config
from .alert_engine import AlertEngine


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def run_alerts(config_path: str | Path | None = None, *, reset_history_requested: bool = False) -> dict[str, Any]:
    result = AlertEngine(config_path, reset_history_requested=reset_history_requested).run()
    config = load_alert_config(config_path)
    update_run_log(config, "success", result.get("output_paths", {}), None, result.get("summary", {}))
    return result


def write_alert_error(config_path: str | Path | None, error: Exception) -> Path:
    config = load_alert_config(config_path)
    output_dir = resolve_path(config["output"]["alert_dir"])
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / "latest_alerts.json"
    payload = {"generated_at": utc_now(), "status": "failed", "errors": [f"{type(error).__name__}: {error}"]}
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    update_run_log(config, "failed", {"latest_alerts_json": str(path)}, str(error), {})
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
    payload["alerts"] = {
        "status": status,
        "output_paths": paths,
        "summary": summary,
        "error": error,
    }
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")

