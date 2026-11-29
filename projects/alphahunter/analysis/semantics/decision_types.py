"""Dataclasses for global Qavorel decision semantics."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class StopLevel:
    stop_type: str
    level: float | None = None
    source: str = "unavailable"
    timeframe: str = "swing"
    distance_from_current_pct: float | None = None
    distance_from_current_atr: float | None = None
    valid_for_execution: bool = False
    realism_label: str = "Unavailable"
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class StopFramework:
    tactical_stop: StopLevel
    swing_invalidation: StopLevel
    structural_invalidation: StopLevel
    thesis_invalidation: StopLevel
    primary_execution_stop_type: str = "unavailable"
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class RewardRiskFramework:
    rr_to_target_1_tactical: float | None = None
    rr_to_target_2_tactical: float | None = None
    rr_to_target_1_swing: float | None = None
    rr_to_target_2_swing: float | None = None
    rr_to_target_1_structural: float | None = None
    rr_to_target_2_structural: float | None = None
    displayed_rr: float | None = None
    displayed_rr_basis: str = "unavailable"
    rr_action: str = "R/R unavailable"
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TimeframeView:
    timeframe: str
    view: str
    confidence: str
    entry_condition: str
    target_context: str
    stop_type: str
    stop_level: float | None
    invalidation: float | None
    reward_risk: float | None
    risk_note: str
    action: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class EventReactionAnalysis:
    recent_event_detected: bool = False
    event_type: str = "unknown"
    event_date: str | None = None
    event_time: str | None = None
    event_result_label: str = "unknown"
    price_reaction_label: str = "unavailable"
    reaction_return_1d: float | None = None
    reaction_return_afterhours: float | None = None
    reaction_volume: float | None = None
    expectation_gap_label: str = "unknown"
    post_event_risk_label: str = "unavailable"
    catalyst_action: str = "Manual Review Required"
    summary: str = "Event reaction unavailable."
    evidence: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class VolatilityRiskProfile:
    beta: float | None = None
    beta_source: str = "unavailable"
    beta_provider_disagreement: bool = False
    atr_percent: float | None = None
    realized_volatility_20d: float | None = None
    realized_volatility_60d: float | None = None
    gap_risk_score: float | None = None
    high_beta_label: str = "Unknown"
    volatility_risk_label: str = "Unknown"
    precision_rounding_mode: str = "normal"
    market_sensitivity_note: str = "Volatility inputs unavailable."
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PrecisionPolicy:
    rounding_mode: str = "normal"
    price_increment: float = 0.1
    high_volatility: bool = False
    false_precision_corrected: bool = False
    user_facing_levels: dict[str, str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AnalystTargetContext:
    analyst_target_low: float | None = None
    analyst_target_average: float | None = None
    analyst_target_high: float | None = None
    analyst_target_source: str = "unavailable"
    target_1_relation_to_consensus: str = "unavailable"
    target_2_relation_to_consensus: str = "unavailable"
    freshness: str = "unavailable"
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class QavorelDecisionSemantics:
    ticker: str
    company_name: str = ""
    source_workflow: str = ""
    source_section: str = ""
    generated_at: str = ""
    trend_view: str = "Unavailable"
    trade_action: str = "Analysis Only"
    execution_readiness: str = "Research Only"
    analysis_timeframes: list[dict[str, Any]] = field(default_factory=list)
    primary_timeframe: str = "swing"
    stop_framework: dict[str, Any] = field(default_factory=dict)
    reward_risk_framework: dict[str, Any] = field(default_factory=dict)
    event_reaction: dict[str, Any] = field(default_factory=dict)
    news_reaction_state: str = "News Unavailable"
    market_sentiment: dict[str, Any] = field(default_factory=dict)
    sector_sentiment: dict[str, Any] = field(default_factory=dict)
    volatility_profile: dict[str, Any] = field(default_factory=dict)
    precision_policy: dict[str, Any] = field(default_factory=dict)
    analyst_target_context: dict[str, Any] = field(default_factory=dict)
    asset_special_cases: list[str] = field(default_factory=list)
    source_confidence: dict[str, Any] = field(default_factory=dict)
    safety_status: dict[str, Any] = field(default_factory=dict)
    reason_summary: str = ""
    bullish_case: list[str] = field(default_factory=list)
    bearish_case: list[str] = field(default_factory=list)
    what_would_change_view: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
