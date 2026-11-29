"""Persistent alert history."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import resolve_path
from .alert_priority import SEVERITY_RANK


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def load_history(path_value: str | Path) -> list[dict[str, Any]]:
    path = resolve_path(path_value)
    if not path.exists():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        backup = path.with_name(f"{path.stem}_corrupt_{utc_now().replace(':', '').replace('-', '')}{path.suffix}")
        path.replace(backup)
        return []
    return payload if isinstance(payload, list) else payload.get("history", []) if isinstance(payload, dict) else []


def reset_history(path_value: str | Path) -> list[str]:
    path = resolve_path(path_value)
    if not path.exists():
        return []
    backup = path.with_name(f"{path.stem}_backup_{utc_now().replace(':', '').replace('-', '')}{path.suffix}")
    path.replace(backup)
    return [str(backup)]


def update_history(history: list[dict[str, Any]], alerts: list[dict[str, Any]], suppressed_alerts: list[dict[str, Any]], generated_at: str) -> list[dict[str, Any]]:
    by_key = {(item.get("ticker"), item.get("alert_type")): dict(item) for item in history}
    for alert in alerts + suppressed_alerts:
        key = (alert.get("ticker"), alert.get("alert_type"))
        prior = by_key.get(key)
        if not prior:
            prior = {
                "alert_id": alert.get("alert_id"),
                "alert_type": alert.get("alert_type"),
                "ticker": alert.get("ticker"),
                "company_name": alert.get("company_name"),
                "first_seen_at": generated_at,
                "times_triggered": 0,
                "suppressed_count": 0,
                "highest_priority_score": 0,
                "highest_severity": "info",
            }
        if alert.get("suppressed"):
            prior["suppressed_count"] = int(prior.get("suppressed_count", 0)) + 1
            prior["status"] = "suppressed"
        else:
            prior["times_triggered"] = int(prior.get("times_triggered", 0)) + 1
            prior["status"] = "repeated" if prior["times_triggered"] > 1 else "active"
        prior["last_seen_at"] = generated_at
        prior["last_severity"] = alert.get("severity")
        prior["last_priority_score"] = alert.get("priority_score", 0)
        prior["last_summary"] = alert.get("summary")
        prior["last_supporting_fields"] = alert.get("supporting_fields", {})
        if alert.get("priority_score", 0) > prior.get("highest_priority_score", 0):
            prior["highest_priority_score"] = alert.get("priority_score", 0)
        if SEVERITY_RANK.get(alert.get("severity", "info"), 0) >= SEVERITY_RANK.get(prior.get("highest_severity", "info"), 0):
            prior["highest_severity"] = alert.get("severity")
        by_key[key] = prior
    return sorted(by_key.values(), key=lambda item: (item.get("last_seen_at", ""), item.get("highest_priority_score", 0)), reverse=True)


def write_history(path_value: str | Path, history: list[dict[str, Any]]) -> None:
    path = resolve_path(path_value)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(history, indent=2, sort_keys=True) + "\n", encoding="utf-8")

