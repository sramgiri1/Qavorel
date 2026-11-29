"""Alert deduplication and cooldown handling."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .alert_priority import severity_increased, sort_alerts


def apply_deduplication(alerts: list[dict[str, Any]], history: list[dict[str, Any]], config: dict[str, Any], generated_at: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if not config.get("deduplication", {}).get("enabled", True):
        return sort_alerts(alerts), []
    history_by_key = {(item.get("ticker"), item.get("alert_type")): item for item in history}
    cooldowns = config.get("deduplication", {}).get("cooldown_days_by_alert_type", {})
    allow_severity = config.get("deduplication", {}).get("allow_repeat_if_severity_increases", True)
    unsuppressed: list[dict[str, Any]] = []
    suppressed: list[dict[str, Any]] = []
    now = _parse_date(generated_at)
    for alert in alerts:
        prior = history_by_key.get((alert.get("ticker"), alert.get("alert_type")))
        if not prior:
            unsuppressed.append(alert)
            continue
        cooldown_days = int(cooldowns.get(alert.get("alert_type"), 1))
        last_seen = _parse_date(prior.get("last_seen_at") or prior.get("first_seen_at"))
        within_cooldown = (now - last_seen).days < cooldown_days if now and last_seen else False
        priority_increase = alert.get("priority_score", 0) - prior.get("last_priority_score", 0)
        if within_cooldown and not (allow_severity and severity_increased(prior.get("last_severity"), alert.get("severity", "info"))) and priority_increase < 10:
            copy = dict(alert)
            copy["suppressed"] = True
            copy["suppression_reason"] = f"same alert type for ticker within {cooldown_days}-day cooldown"
            suppressed.append(copy)
        else:
            unsuppressed.append(alert)
    return sort_alerts(unsuppressed), sort_alerts(suppressed)


def _parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    text = value.replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)

