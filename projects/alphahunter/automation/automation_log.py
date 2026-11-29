"""Automation log writing for Qavorel market brief runs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import brand_metadata

from .automation_config import automation_output_dir


def timestamp_for_path(value: str) -> str:
    return value.replace("-", "").replace(":", "").replace("+00:00", "Z").replace("Z", "Z")


def write_automation_log(config: dict[str, Any], log_payload: dict[str, Any]) -> dict[str, Path]:
    output_dir = automation_output_dir(config)
    latest = output_dir / "latest_automation_log.json"
    timestamped = output_dir / f"automation_log_{timestamp_for_path(log_payload['started_at'])}.json"
    log_payload = {**brand_metadata(), **log_payload}
    text = json.dumps(log_payload, indent=2, sort_keys=True) + "\n"
    latest.write_text(text, encoding="utf-8")
    timestamped.write_text(text, encoding="utf-8")
    return {"latest": latest, "timestamped": timestamped}
