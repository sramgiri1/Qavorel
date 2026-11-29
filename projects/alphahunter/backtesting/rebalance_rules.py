"""Rebalance date generation and trading-calendar alignment."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta


def _parse(value: str) -> date:
    return datetime.strptime(value, "%Y-%m-%d").date()


def _format(value: date) -> str:
    return value.isoformat()


def get_next_trading_day(date_value: str, price_calendar: list[str]) -> str | None:
    for day in sorted(price_calendar):
        if day >= date_value:
            return day
    return None


def get_previous_trading_day(date_value: str, price_calendar: list[str]) -> str | None:
    previous = [day for day in sorted(price_calendar) if day <= date_value]
    return previous[-1] if previous else None


def align_rebalance_date(date_value: str, rule: str, price_calendar: list[str]) -> str | None:
    if rule == "first_trading_day":
        return get_next_trading_day(date_value, price_calendar)
    if rule == "last_trading_day":
        return get_previous_trading_day(date_value, price_calendar)
    if rule == "calendar_day":
        return get_next_trading_day(date_value, price_calendar)
    return date_value if date_value in set(price_calendar) else get_next_trading_day(date_value, price_calendar)


def _period_key(day: str, frequency: str) -> str:
    parsed = _parse(day)
    if frequency == "daily":
        return day
    if frequency == "weekly":
        year, week, _ = parsed.isocalendar()
        return f"{year}-W{week:02d}"
    if frequency == "monthly":
        return day[:7]
    if frequency == "quarterly":
        quarter = (parsed.month - 1) // 3 + 1
        return f"{parsed.year}-Q{quarter}"
    if frequency == "annually":
        return str(parsed.year)
    raise ValueError(f"Unsupported rebalance frequency: {frequency}")


def generate_rebalance_dates(start_date: str, end_date: str, frequency: str, price_calendar: list[str], rule: str = "last_trading_day") -> list[str]:
    calendar = sorted(day for day in price_calendar if start_date <= day <= end_date)
    if not calendar:
        return []
    if frequency == "daily":
        return calendar
    grouped: dict[str, list[str]] = defaultdict(list)
    for day in calendar:
        grouped[_period_key(day, frequency)].append(day)
    dates = []
    for days in grouped.values():
        candidate = days[0] if rule == "first_trading_day" else days[-1]
        aligned = align_rebalance_date(candidate, rule, calendar)
        if aligned:
            dates.append(aligned)
    return sorted(set(dates))
