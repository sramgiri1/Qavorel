"""Daily-bar freshness judged against the most recent completed US trading session."""

from __future__ import annotations

import json
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from .config import resolve_path

HOLIDAY_FILE = "projects/alphahunter/automation/config/market_holidays.example.json"
MARKET_CLOSE = time(16, 0)


def ny_now(now: datetime | None = None) -> datetime:
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    return current.astimezone(ZoneInfo("America/New_York"))


def load_market_holidays() -> set[str]:
    path = resolve_path(HOLIDAY_FILE)
    if not path.exists():
        return set()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return set()
    holidays = payload.get("holidays", []) if isinstance(payload, dict) else []
    return {str(item) for item in holidays}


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
    if is_trading_day(today, holidays) and current.time() >= MARKET_CLOSE:
        return today
    return previous_trading_day(today, holidays)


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


def sanitize_price_history(
    history: list[dict[str, Any]] | None,
    *,
    fallback_close: float | None = None,
) -> list[dict[str, Any]]:
    rows = [dict(row) for row in (history or []) if isinstance(row, dict)]
    rows.sort(key=lambda item: str(item.get("date") or item.get("Date") or ""))
    cleaned: list[dict[str, Any]] = []
    for index, row in enumerate(rows):
        close = _first_number(row, ("adjusted_close", "adj_close", "close", "Close", "Adj Close"))
        if close is None and index == len(rows) - 1:
            close = fallback_close or _first_number(row, ("open", "Open", "high", "High", "low", "Low"))
            if close is None and cleaned:
                close = _first_number(cleaned[-1], ("adjusted_close", "close"))
        if close is None:
            continue
        row["close"] = _first_number(row, ("close", "Close")) or close
        row["adjusted_close"] = _first_number(row, ("adjusted_close", "adj_close", "Adj Close")) or close
        if row.get("open") in {None, ""}:
            row["open"] = close
        if row.get("high") in {None, ""}:
            row["high"] = close
        if row.get("low") in {None, ""}:
            row["low"] = close
        cleaned.append(row)
    return cleaned


def latest_complete_bar_date(history: list[dict[str, Any]] | None) -> str | None:
    cleaned = sanitize_price_history(history)
    if not cleaned:
        return None
    return str(cleaned[-1].get("date") or cleaned[-1].get("Date") or "")[:10] or None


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
