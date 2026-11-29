"""File-backed dashboard action status, audit, and preview manifest store."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .dashboard_action_renderer import render_action_audit_html, render_manifest_html, render_status_html
from .dashboard_config import (
    DASHBOARD_ACTION_AUDIT_HTML,
    DASHBOARD_ACTION_AUDIT_JSON,
    DASHBOARD_ACTION_DIR,
    DASHBOARD_ACTION_MANIFEST_HTML,
    DASHBOARD_ACTION_MANIFEST_JSON,
    DASHBOARD_ACTION_STATUS_JSON,
)


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def ensure_action_dir() -> None:
    DASHBOARD_ACTION_DIR.mkdir(parents=True, exist_ok=True)


def write_action_status(payload: dict[str, Any]) -> dict[str, Any]:
    ensure_action_dir()
    payload = dict(payload)
    payload.setdefault("updated_at", utc_now())
    DASHBOARD_ACTION_STATUS_JSON.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (DASHBOARD_ACTION_STATUS_JSON.with_suffix(".html")).write_text(render_status_html(payload), encoding="utf-8")
    return payload


def read_latest_status() -> dict[str, Any]:
    if not DASHBOARD_ACTION_STATUS_JSON.exists():
        return {}
    try:
        loaded = json.loads(DASHBOARD_ACTION_STATUS_JSON.read_text(encoding="utf-8"))
        return loaded if isinstance(loaded, dict) else {}
    except Exception:
        return {}


def action_status_path(action_id: str) -> Path:
    safe = "".join(ch for ch in str(action_id) if ch.isalnum() or ch in {"-", "_"})[:80] or "unknown"
    return DASHBOARD_ACTION_DIR / f"action_{safe}.json"


def write_action_status_by_id(action_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    ensure_action_dir()
    payload = write_action_status(payload)
    action_status_path(action_id).write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return payload


def read_action_status(action_id: str) -> dict[str, Any]:
    path = action_status_path(action_id)
    if path.exists():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            return loaded if isinstance(loaded, dict) else {}
        except Exception:
            return {}
    latest = read_latest_status()
    if latest.get("action_id") == action_id:
        return latest
    return {}


def append_action_audit(record: dict[str, Any]) -> dict[str, Any]:
    ensure_action_dir()
    payload = read_action_audit()
    records = payload.get("records") if isinstance(payload.get("records"), list) else []
    records.append(dict(record))
    payload = {"generated_at": utc_now(), "records": records[-250:]}
    DASHBOARD_ACTION_AUDIT_JSON.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    DASHBOARD_ACTION_AUDIT_HTML.write_text(render_action_audit_html(payload), encoding="utf-8")
    return payload


def read_action_audit() -> dict[str, Any]:
    if not DASHBOARD_ACTION_AUDIT_JSON.exists():
        return {"generated_at": utc_now(), "records": []}
    try:
        loaded = json.loads(DASHBOARD_ACTION_AUDIT_JSON.read_text(encoding="utf-8"))
        return loaded if isinstance(loaded, dict) else {"generated_at": utc_now(), "records": []}
    except Exception:
        return {"generated_at": utc_now(), "records": []}


def write_preview_manifest(payload: dict[str, Any]) -> dict[str, Any]:
    ensure_action_dir()
    DASHBOARD_ACTION_MANIFEST_JSON.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    DASHBOARD_ACTION_MANIFEST_HTML.write_text(render_manifest_html(payload), encoding="utf-8")
    return payload


def read_preview_manifest(preview_id: str | None = None) -> dict[str, Any]:
    if not DASHBOARD_ACTION_MANIFEST_JSON.exists():
        return {}
    try:
        loaded = json.loads(DASHBOARD_ACTION_MANIFEST_JSON.read_text(encoding="utf-8"))
        manifest = loaded if isinstance(loaded, dict) else {}
    except Exception:
        return {}
    if preview_id and manifest.get("dashboard_preview_id") != preview_id:
        return {}
    return manifest
