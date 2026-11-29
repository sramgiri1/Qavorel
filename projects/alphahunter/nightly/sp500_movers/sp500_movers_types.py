"""Typed records for S&P 500 mover outputs."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class SP500Mover:
    rank: int | None
    ticker: str
    company_name: str = ""
    sector: str = "Unknown"
    current_price: float | None = None
    previous_close: float | None = None
    percent_change_1d: float | None = None
    dollar_volume: float | None = None
    relative_volume: float | None = None
    atr_move: float | None = None
    volume_confirmation: str = "Unknown"
    close_location: float | None = None
    mover_score: float = 0.0
    mover_type: str = "Unusual Volume Watch"
    move_reason: str = ""
    mover_time_window: str = "1-3 trading days"
    follow_through_watch_level: float | None = None
    fade_watch_level: float | None = None
    mover_next_check_bullets: list[str] = field(default_factory=list)
    data_freshness: str = "saved data"
    source_paths: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
