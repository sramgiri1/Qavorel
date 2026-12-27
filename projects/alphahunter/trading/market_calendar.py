"""US equity session helpers using America/New_York."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

MARKET_TZ = ZoneInfo("America/New_York")


def trading_now(now: datetime | None = None) -> datetime:
    if now is None:
        return datetime.now(MARKET_TZ)
    if now.tzinfo is None:
        return now.replace(tzinfo=MARKET_TZ)
    return now.astimezone(MARKET_TZ)


def trading_date(now: datetime | date | str | None = None) -> date:
    if now is None:
        return trading_now().date()
    if isinstance(now, datetime):
        return trading_now(now).date()
    if isinstance(now, date):
        return now
    text = str(now).strip()
    if not text:
        return trading_now().date()
    if "T" in text or text.endswith("Z"):
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return trading_now(parsed).date()
    return date.fromisoformat(text[:10])


def trading_date_iso(now: datetime | date | str | None = None) -> str:
    return trading_date(now).isoformat()


def next_weekday(value: date) -> date:
    nxt = value + timedelta(days=1)
    while nxt.weekday() >= 5:
        nxt += timedelta(days=1)
    return nxt


def previous_weekday(value: date) -> date:
    prev = value - timedelta(days=1)
    while prev.weekday() >= 5:
        prev -= timedelta(days=1)
    return prev


def add_trading_sessions(value: date, sessions: int) -> date:
    current = value
    step = 1 if sessions >= 0 else -1
    remaining = abs(int(sessions))
    while remaining:
        current = current + timedelta(days=step)
        if current.weekday() < 5:
            remaining -= 1
    return current


def utc_now() -> datetime:
    return datetime.now(timezone.utc)
