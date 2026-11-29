"""Small scheduling helpers for AlphaHunter pre-market automation."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from .trading_calendar import should_run_today


def evaluate_run_window(config: dict[str, Any], *, current_time: datetime | None = None, force: bool = False) -> dict[str, Any]:
    return should_run_today(config, current_time=current_time, force=force)

