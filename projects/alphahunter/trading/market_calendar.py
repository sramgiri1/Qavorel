"""US equity session helpers using America/New_York."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

MARKET_TZ = ZoneInfo("America/New_York")
REGULAR_OPEN = time(9, 30)
REGULAR_CLOSE = time(16, 0)
EARLY_CLOSE = time(13, 0)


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


def session_close_time(day: date) -> time:
    """Return the regular-session close, including official NYSE early closes."""
    from projects.alphahunter.nightly.daily_bar_freshness import computed_nyse_early_closes

    if day.isoformat() in computed_nyse_early_closes(day.year):
        return EARLY_CLOSE
    return REGULAR_CLOSE


def is_regular_session_open(now: datetime | None = None) -> tuple[bool, str | None]:
    """True only during the NYSE regular session on a trading day."""
    from projects.alphahunter.nightly.daily_bar_freshness import is_trading_day

    current = trading_now(now)
    day = current.date()
    if not is_trading_day(day):
        return False, "market_closed"
    open_dt = datetime.combine(day, REGULAR_OPEN, tzinfo=MARKET_TZ)
    close_dt = datetime.combine(day, session_close_time(day), tzinfo=MARKET_TZ)
    if current < open_dt:
        return False, "before_regular_open"
    if current >= close_dt:
        return False, "after_regular_close"
    return True, None
