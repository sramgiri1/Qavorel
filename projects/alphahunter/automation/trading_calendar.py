"""Simple US trading-day checks for the pre-market automation MVP."""

from __future__ import annotations

import json
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None

from .automation_config import resolve_path


def timezone_for(config: dict[str, Any]):
    if ZoneInfo is None:
        return None
    try:
        return ZoneInfo(config.get("timezone", "America/New_York"))
    except Exception:
        return ZoneInfo("UTC")


def now_in_timezone(config: dict[str, Any]) -> datetime:
    tz = timezone_for(config)
    return datetime.now(tz) if tz else datetime.now()


def load_holidays(config: dict[str, Any]) -> set[str]:
    holidays: set[str] = set()
    holiday_file = config.get("holiday_calendar_file")
    if holiday_file:
        path = resolve_path(holiday_file)
        if path.exists():
            with path.open("r", encoding="utf-8") as handle:
                payload = json.load(handle)
            holidays.update(str(item) for item in payload.get("holidays", []))
    from projects.alphahunter.nightly.daily_bar_freshness import load_market_holidays

    holidays.update(load_market_holidays())
    return holidays


def is_trading_day(day: date, config: dict[str, Any], *, force: bool = False) -> tuple[bool, str | None]:
    if force:
        return True, None
    if config.get("skip_weekends", True) and day.weekday() >= 5:
        return False, "weekend"
    if config.get("skip_market_holidays", True) and day.isoformat() in load_holidays(config):
        return False, "market_holiday"
    return True, None


def target_run_datetime(day: date, config: dict[str, Any]) -> datetime:
    hour, minute = [int(part) for part in config.get("market_open_time", "09:30").split(":", 1)]
    market_open = datetime.combine(day, time(hour=hour, minute=minute))
    target = market_open - timedelta(minutes=int(config.get("run_minutes_before_open", 60)))
    tz = timezone_for(config)
    return target.replace(tzinfo=tz) if tz else target


def should_run_today(config: dict[str, Any], *, current_time: datetime | None = None, force: bool = False) -> dict[str, Any]:
    current = current_time or now_in_timezone(config)
    trading, reason = is_trading_day(current.date(), config, force=force)
    return {
        "date": current.date().isoformat(),
        "current_time": current.isoformat(),
        "is_trading_day": trading,
        "skip_reason": reason,
        "target_run_time": target_run_datetime(current.date(), config).isoformat(),
    }

