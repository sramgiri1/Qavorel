"""Shared Qavorel research card contract for digest and report renderers."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


CARD_KINDS = {
    "sp500_setup",
    "market_setup",
    "emerging_leader",
    "research_plan",
    "broker_preview",
}


@dataclass
class QavorelResearchCard:
    card_kind: str
    rank: int | None = None
    ticker: str = ""
    company_name: str = ""
    sector: str = "Unknown"
    industry: str = ""
    theme: str = ""
    signal: str = ""
    setup_type: str = "Research Setup"
    setup_stage: str = ""
    plan_status: str = ""
    current_price: float | str | None = None
    breakout_level: float | str | None = None
    distance_to_breakout_pct: float | str | None = None
    ideal_entry_low: float | str | None = None
    ideal_entry_high: float | str | None = None
    entry_zone: str = ""
    trigger_price: float | str | None = None
    target_1: float | str | None = None
    target_2: float | str | None = None
    stretch_target: float | str | None = None
    invalidation_level: float | str | None = None
    reward_risk_from_entry: float | str | None = None
    reward_risk_from_current: float | str | None = None
    reward_risk: str = ""
    time_horizon: str = ""
    activation_trigger: str = ""
    activation_trigger_bullets: list[str] = field(default_factory=list)
    atr_check: str = ""
    volume_confirmation: str = ""
    accumulation_label: str = ""
    relative_strength: str = ""
    setup_quality: str = ""
    setup_quality_score: float | str | None = None
    setup_quality_band: str = ""
    event_risk: str = ""
    data_freshness: str = ""
    price_vs_entry_bullets: list[str] = field(default_factory=list)
    price_vs_breakout_bullets: list[str] = field(default_factory=list)
    reward_risk_bullets: list[str] = field(default_factory=list)
    setup_quality_bullets: list[str] = field(default_factory=list)
    why_selected_bullets: list[str] = field(default_factory=list)
    thesis_bullets: list[str] = field(default_factory=list)
    watch_first_bullets: list[str] = field(default_factory=list)
    review_signal_bullets: list[str] = field(default_factory=list)
    caution_bullets: list[str] = field(default_factory=list)
    event_risk_bullets: list[str] = field(default_factory=list)
    data_freshness_bullets: list[str] = field(default_factory=list)
    next_check_bullets: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
