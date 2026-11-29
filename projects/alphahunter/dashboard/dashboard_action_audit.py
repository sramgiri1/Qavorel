"""Dashboard action audit helpers."""

from __future__ import annotations

from typing import Any

from .dashboard_action_security import redact_payload
from .dashboard_action_store import append_action_audit, utc_now


def write_action_audit(record: dict[str, Any]) -> dict[str, Any]:
    safe = dict(record)
    safe["payload"] = redact_payload(safe.get("payload") if isinstance(safe.get("payload"), dict) else {})
    safe.setdefault("requested_at", utc_now())
    return append_action_audit(safe)


def write_disabled_action_audit(action_type: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    record = {
        "requested_at": utc_now(),
        "action_type": action_type,
        "status": "disabled",
        "mutating": False,
        "message": "Action server is disabled. Restart with --dashboard-actions-enabled.",
        "payload": payload or {},
        "payload_keys": sorted((payload or {}).keys()),
        "broker_preview_called": False,
        "broker_place_called": False,
        "production_endpoint_used": False,
        "live_orders_placed": 0,
    }
    write_action_audit(record)
    return record
