"""Alert hooks for broker safety events."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from projects.alphahunter.broker.broker_redaction import redact

ALERT_DIR = Path("projects/alphahunter/output/broker/alerts")
ALERT_JSONL = ALERT_DIR / "broker_alerts.jsonl"
ALERT_HOOKS: list[Callable[[dict[str, Any]], None]] = []

ALERT_KILL_SWITCH = "kill_switch_activated"
ALERT_OAUTH_TOKEN_EXPIRY = "oauth_token_expiry"
ALERT_RECONCILIATION_FAILURE = "reconciliation_failure"


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def register_alert_hook(hook: Callable[[dict[str, Any]], None]) -> None:
    ALERT_HOOKS.append(hook)


def emit_broker_alert(
    alert_type: str,
    *,
    message: str,
    environment: str = "sandbox",
    details: dict[str, Any] | None = None,
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    event = {
        "alert_type": alert_type,
        "timestamp": utc_now(),
        "environment": environment,
        "message": message,
        "safe_details": redact(details or {}),
        "severity": "critical" if alert_type in {ALERT_KILL_SWITCH, ALERT_RECONCILIATION_FAILURE} else "warning",
    }
    out_dir = Path(output_dir) if output_dir else ALERT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / ALERT_JSONL.name
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(event, sort_keys=True) + "\n")
    for hook in list(ALERT_HOOKS):
        try:
            hook(event)
        except Exception:
            continue
    return event


def read_broker_alerts(path: str | Path = ALERT_JSONL, limit: int = 200) -> list[dict[str, Any]]:
    alert_path = Path(path)
    if not alert_path.exists():
        return []
    rows: list[dict[str, Any]] = []
    for line in alert_path.read_text(encoding="utf-8", errors="replace").splitlines()[-limit:]:
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(item, dict):
            rows.append(item)
    return rows
