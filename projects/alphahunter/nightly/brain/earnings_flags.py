"""Earnings timing flags for Brain v2."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any


def detect_earnings_flags(candidate: dict[str, Any], config: dict[str, Any], as_of: str | None = None) -> dict[str, Any]:
    signals = candidate.get("signals", {})
    section = config.get("earnings", {})
    upcoming_window = int(section.get("upcoming_earnings_window_days", 14))
    recent_window = int(section.get("post_earnings_window_days", 7))
    today = _date(as_of) or datetime.now(timezone.utc).date()
    next_date = _date(signals.get("upcoming_earnings_date") or signals.get("earnings_date"))
    last_date = _date(signals.get("last_earnings_date"))
    days_until = (next_date - today).days if next_date else None
    days_since = (today - last_date).days if last_date else None
    return {
        "earnings_data_available": bool(next_date or last_date),
        "upcoming_earnings_within_14d": days_until is not None and 0 <= days_until <= upcoming_window,
        "upcoming_earnings_date": next_date.isoformat() if next_date else None,
        "days_until_earnings": days_until,
        "recent_earnings_within_7d": days_since is not None and 0 <= days_since <= recent_window,
        "days_since_earnings": days_since,
        "missing_earnings_date": not bool(next_date or last_date),
    }


def _date(value: Any) -> date | None:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, str) and value:
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).date()
        except ValueError:
            try:
                return datetime.strptime(value[:10], "%Y-%m-%d").date()
            except ValueError:
                return None
    return None

