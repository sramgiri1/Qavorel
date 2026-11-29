"""Typed records for Emerging Leader outputs."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class EmergingLeaderCandidate:
    rank: int | None
    ticker: str
    company_name: str = ""
    sector: str = "Unknown"
    industry: str = ""
    sp500_member: bool = False
    core50_member: bool = False
    current_price: float | None = None
    market_cap: float | None = None
    average_dollar_volume_20d: float | None = None
    theme: str = "Unknown / Other"
    theme_strength_score: float = 0.0
    emerging_score: float = 0.0
    pre_breakout_stage: str = "Watch only"
    setup_type: str = "Pre-Breakout Base"
    setup_family: str = "breakout"
    base_type: str = "No clean base"
    base_days: int = 0
    base_quality_score: float = 0.0
    early_stage_warning: bool = False
    breakout_level: float | None = None
    distance_to_breakout_pct: float | None = None
    ideal_entry_low: float | None = None
    ideal_entry_high: float | None = None
    ideal_entry_mid: float | None = None
    entry_zone: str = ""
    trigger_price: float | None = None
    target_1: float | None = None
    target_2: float | None = None
    stretch_target: float | None = None
    target_2_status: str = "unknown"
    target_2_distance_atr: float | None = None
    stretch_target_status: str = "unknown"
    invalidation_level: float | None = None
    invalidation: float | None = None
    reward_risk_from_entry: float | None = None
    reward_risk_from_current: float | None = None
    reward_risk: str = ""
    time_horizon: str = "Manual timing review"
    activation_trigger: str = ""
    activation_trigger_bullets: list[str] = field(default_factory=list)
    review_signals: list[str] = field(default_factory=list)
    atr_check: str = "Unknown"
    atr_check_score: float = 0.0
    atr_check_bullets: list[str] = field(default_factory=list)
    volume_confirmation: str = "Unknown"
    accumulation_label: str = "Unknown"
    accumulation_score: float = 0.0
    accumulation_bullets: list[str] = field(default_factory=list)
    relative_strength: str = "Benchmark unavailable"
    relative_strength_score: float = 0.0
    relative_strength_bullets: list[str] = field(default_factory=list)
    fundamental_acceleration_label: str = "Unknown"
    fundamental_acceleration_score: float = 0.0
    catalyst_context: str = "Catalyst data unavailable"
    catalyst_context_score: float = 0.0
    thesis_bullets: list[str] = field(default_factory=list)
    why_emerging_bullets: list[str] = field(default_factory=list)
    caution_bullets: list[str] = field(default_factory=list)
    next_check_bullets: list[str] = field(default_factory=list)
    completion_status: str = "incomplete"
    completion_reasons: list[str] = field(default_factory=list)
    data_freshness: str = "saved provider data"
    provider_calls_made: int = 0
    fmp_calls_made: int = 0
    source_paths: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
