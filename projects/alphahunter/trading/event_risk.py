"""Parse earnings/event dates and enforce event-risk windows."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

from .market_calendar import trading_date

MONTHS = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}


def parse_event_date(value: Any, *, today: date | None = None) -> date | None:
    if value in {None, ""}:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not text:
        return None
    iso = text[:10]
    try:
        return date.fromisoformat(iso)
    except ValueError:
        pass
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
    except ValueError:
        pass
    slash = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{2,4})\b", text)
    if slash:
        month, day, year = int(slash.group(1)), int(slash.group(2)), int(slash.group(3))
        if year < 100:
            year += 2000
        try:
            return date(year, month, day)
        except ValueError:
            return None
    named = re.search(
        r"\b(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s+(\d{1,2})(?:,?\s*(\d{4}))?\b",
        text,
        flags=re.IGNORECASE,
    )
    if named:
        month = MONTHS[named.group(1).lower()]
        day = int(named.group(2))
        year = int(named.group(3) or (today or trading_date()).year)
        try:
            parsed = date(year, month, day)
        except ValueError:
            return None
        if named.group(3) is None and parsed < (today or trading_date()):
            try:
                parsed = date(year + 1, month, day)
            except ValueError:
                return None
        return parsed
    relative = re.search(r"earnings\s+(?:in|within)\s+(\d+)\s+days?", text, flags=re.IGNORECASE)
    if relative:
        from datetime import timedelta

        return (today or trading_date()) + timedelta(days=int(relative.group(1)))
    return None


def candidate_earnings_date(candidate: dict[str, Any], *, today: date | None = None) -> date | None:
    for key in (
        "earnings_date",
        "next_earnings_date",
        "report_date",
        "earnings_report_date",
        "event_date",
    ):
        parsed = parse_event_date(candidate.get(key), today=today)
        if parsed:
            return parsed
    for key in ("event_risk_label", "event_risk", "event_risk_warning", "earnings_risk_mode"):
        parsed = parse_event_date(candidate.get(key), today=today)
        if parsed:
            return parsed
    return None


def days_until_event(candidate: dict[str, Any], *, today: date | None = None) -> int | None:
    as_of = today or trading_date()
    event = candidate_earnings_date(candidate, today=as_of)
    if event is None:
        return None
    return (event - as_of).days


def event_risk_blockers(candidate: dict[str, Any], *, block_days: int, today: date | None = None) -> list[str]:
    blockers: list[str] = []
    as_of = today or trading_date()
    days = days_until_event(candidate, today=as_of)
    if block_days > 0 and days is not None and 0 <= days <= int(block_days):
        blockers.append("blocked_event_risk_within_days")
    label = " ".join(
        str(candidate.get(key) or "")
        for key in ("event_risk_label", "event_risk", "event_risk_warning", "hold_through_status")
    ).lower()
    if days is None and ("earnings within" in label or "blocked_hold_through_event" in label):
        blockers.append("blocked_event_risk")
    return blockers
