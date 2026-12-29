"""Daily-bar freshness judged against the most recent completed US trading session."""

from __future__ import annotations

import json
from datetime import date, datetime, time, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from .config import resolve_path

HOLIDAY_FILE = "projects/alphahunter/automation/config/market_holidays.example.json"
MARKET_CLOSE = time(16, 0)
POST_CLOSE_GRACE = timedelta(minutes=90)
SANITIZE_STATS = {"repaired_latest_bars": 0, "dropped_latest_bars": 0}


def ny_now(now: datetime | None = None) -> datetime:
    if now is None:
        from .replay_clock import utc_now

        current = utc_now()
    else:
        current = now
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    return current.astimezone(ZoneInfo("America/New_York"))


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    cursor = date(year, month, 1)
    while cursor.weekday() != weekday:
        cursor += timedelta(days=1)
    return cursor + timedelta(weeks=n - 1)


def _last_weekday(year: int, month: int, weekday: int) -> date:
    if month == 12:
        cursor = date(year + 1, 1, 1) - timedelta(days=1)
    else:
        cursor = date(year, month + 1, 1) - timedelta(days=1)
    while cursor.weekday() != weekday:
        cursor -= timedelta(days=1)
    return cursor


def _observed(day: date) -> date:
    if day.weekday() == 5:
        return day - timedelta(days=1)
    if day.weekday() == 6:
        return day + timedelta(days=1)
    return day


def _observed_new_year(day: date) -> date | None:
    """NYSE New Year's Day observance.

    If January 1 falls on Saturday, NYSE does not close the preceding Friday.
    If it falls on Sunday, the holiday is observed on Monday.
    """
    if day.weekday() == 5:
        return None
    if day.weekday() == 6:
        return day + timedelta(days=1)
    return day


def _easter(year: int) -> date:
    a = year % 19
    b = year // 100
    c = year % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = ((h + l - 7 * m + 114) % 31) + 1
    return date(year, month, day)


def computed_nyse_holidays(year: int) -> set[str]:
    holidays: set[date] = {
        _nth_weekday(year, 1, 0, 3),
        _nth_weekday(year, 2, 0, 3),
        _easter(year) - timedelta(days=2),
        _last_weekday(year, 5, 0),
        _observed(date(year, 6, 19)),
        _observed(date(year, 7, 4)),
        _nth_weekday(year, 9, 0, 1),
        _nth_weekday(year, 11, 3, 4),
        _observed(date(year, 12, 25)),
    }
    new_year = _observed_new_year(date(year, 1, 1))
    if new_year is not None:
        holidays.add(new_year)
    next_new_year = _observed_new_year(date(year + 1, 1, 1))
    if next_new_year is not None and next_new_year.year == year:
        holidays.add(next_new_year)
    return {day.isoformat() for day in holidays}


def computed_nyse_early_closes(year: int) -> set[str]:
    """Official NYSE 1:00 p.m. ET early closes. Full holidays are excluded."""
    holidays = computed_nyse_holidays(year)
    closes: set[date] = set()
    thanksgiving = _nth_weekday(year, 11, 3, 4)
    closes.add(thanksgiving + timedelta(days=1))
    christmas_eve = date(year, 12, 24)
    if christmas_eve.weekday() < 5 and christmas_eve.isoformat() not in holidays:
        closes.add(christmas_eve)
    july3 = date(year, 7, 3)
    if date(year, 7, 4).weekday() < 5 and july3.weekday() < 5 and july3.isoformat() not in holidays:
        closes.add(july3)
    return {day.isoformat() for day in closes if day.isoformat() not in holidays}


def load_market_holidays(years: list[int] | None = None) -> set[str]:
    holidays: set[str] = set()
    path = resolve_path(HOLIDAY_FILE)
    if path.exists():
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            holidays.update(str(item) for item in (payload.get("holidays", []) if isinstance(payload, dict) else []))
        except Exception:
            pass
    current_year = ny_now().year
    for year in years or [current_year - 1, current_year, current_year + 1, current_year + 2]:
        holidays.update(computed_nyse_holidays(year))
    return holidays


def is_trading_day(day: date, holidays: set[str] | None = None) -> bool:
    closed = holidays if holidays is not None else load_market_holidays()
    return day.weekday() < 5 and day.isoformat() not in closed


def previous_trading_day(day: date, holidays: set[str] | None = None) -> date:
    closed = holidays if holidays is not None else load_market_holidays()
    cursor = day - timedelta(days=1)
    while not is_trading_day(cursor, closed):
        cursor -= timedelta(days=1)
    return cursor


def latest_completed_session(now: datetime | None = None) -> date:
    current = ny_now(now)
    holidays = load_market_holidays()
    today = current.date()
    close_dt = datetime.combine(today, MARKET_CLOSE, tzinfo=current.tzinfo)
    if is_trading_day(today, holidays) and current >= close_dt + POST_CLOSE_GRACE:
        return today
    return previous_trading_day(today, holidays)


def cache_needs_post_close_refresh(payload: dict[str, Any], *, now: datetime | None = None) -> bool:
    current = ny_now(now)
    if not is_trading_day(current.date()) or current.time() < MARKET_CLOSE:
        return False
    stamp = str(payload.get("cached_at") or "")
    if not stamp:
        return False
    try:
        cached_at = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        if cached_at.tzinfo is None:
            cached_at = cached_at.replace(tzinfo=timezone.utc)
        cached_ny = cached_at.astimezone(ZoneInfo("America/New_York"))
    except Exception:
        return False
    return cached_ny.date() == current.date() and cached_ny.time() < MARKET_CLOSE


def parse_bar_date(value: Any) -> date | None:
    text = str(value or "")[:10]
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def daily_bar_is_fresh(latest_bar_date: Any, *, now: datetime | None = None) -> bool:
    parsed = parse_bar_date(latest_bar_date)
    if parsed is None:
        return False
    return parsed >= latest_completed_session(now)


def reset_sanitize_stats() -> None:
    SANITIZE_STATS["repaired_latest_bars"] = 0
    SANITIZE_STATS["dropped_latest_bars"] = 0


def sanitize_price_history(
    history: list[dict[str, Any]] | None,
    *,
    session_quote: float | None = None,
    session_quote_date: str | None = None,
    session_quote_adjusted: float | None = None,
) -> list[dict[str, Any]]:
    rows = [dict(row) for row in (history or []) if isinstance(row, dict)]
    rows.sort(key=lambda item: str(item.get("date") or item.get("Date") or ""))
    cleaned: list[dict[str, Any]] = []
    for index, row in enumerate(rows):
        close = _first_number(row, ("close", "Close"))
        adjusted = _first_number(row, ("adjusted_close", "adj_close", "Adj Close"))
        is_latest = index == len(rows) - 1
        if close is None and adjusted is None and is_latest:
            filled = _same_session_quote_fill(row, session_quote, session_quote_date, session_quote_adjusted)
            if filled is not None:
                close, adjusted = filled
                SANITIZE_STATS["repaired_latest_bars"] += 1
            else:
                SANITIZE_STATS["dropped_latest_bars"] += 1
                continue
        elif close is None and adjusted is None:
            continue
        if close is None:
            close = adjusted
        if adjusted is None:
            adjusted = close
        row["close"] = close
        row["adjusted_close"] = adjusted
        cleaned.append(row)
    return cleaned


def latest_complete_bar_date(history: list[dict[str, Any]] | None) -> str | None:
    cleaned = sanitize_price_history(history)
    if not cleaned:
        return None
    return str(cleaned[-1].get("date") or cleaned[-1].get("Date") or "")[:10] or None


def _same_session_quote_fill(
    row: dict[str, Any],
    session_quote: float | None,
    session_quote_date: str | None,
    session_quote_adjusted: float | None,
) -> tuple[float, float] | None:
    if session_quote is None:
        return None
    bar_date = str(row.get("date") or row.get("Date") or "")[:10]
    if not session_quote_date or session_quote_date[:10] != bar_date:
        return None
    high = _first_number(row, ("high", "High"))
    low = _first_number(row, ("low", "Low"))
    if high is None or low is None:
        return None
    if session_quote < low or session_quote > high:
        return None
    adjusted = session_quote_adjusted if session_quote_adjusted is not None else session_quote
    return session_quote, adjusted


def _first_number(row: dict[str, Any], keys: tuple[str, ...]) -> float | None:
    for key in keys:
        value = row.get(key)
        try:
            if value in {None, ""}:
                continue
            number = float(value)
        except (TypeError, ValueError):
            continue
        if number == number:
            return number
    return None
