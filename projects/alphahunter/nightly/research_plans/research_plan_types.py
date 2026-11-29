"""Typed records for local-only research plan cards."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


ResearchPlanConfig = dict[str, Any]


@dataclass
class ResearchPlanWarning:
    message: str
    ticker: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ResearchPlanError:
    message: str
    ticker: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PriceHistoryBundle:
    ticker: str
    company_name: str = ""
    price_history_days: int = 0
    latest_price: float | None = None
    latest_date: str | None = None
    is_fresh: bool = False
    dataframe_ready: bool = False
    close_source: str = "unknown"
    adjusted_close_used: bool = False
    local_only_mode: bool = True
    provider_calls_made: int = 0
    fmp_calls_made: int = 0
    records: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PriceLevelContext:
    ticker: str
    current_price: float | None = None
    latest_close: float | None = None
    latest_high: float | None = None
    latest_low: float | None = None
    atr_14: float | None = None
    atr_percent: float | None = None
    sma_20: float | None = None
    sma_50: float | None = None
    sma_200: float | None = None
    ema_12: float | None = None
    ema_26: float | None = None
    vwap: float | None = None
    bollinger_high: float | None = None
    bollinger_low: float | None = None
    bollinger_mid: float | None = None
    donchian_high: float | None = None
    donchian_low: float | None = None
    high_20d: float | None = None
    low_20d: float | None = None
    high_50d: float | None = None
    low_50d: float | None = None
    high_52w: float | None = None
    low_52w: float | None = None
    recent_swing_high: float | None = None
    recent_swing_low: float | None = None
    nearest_support: float | None = None
    nearest_resistance: float | None = None
    price_history_days: int = 0
    blocked: bool = False
    block_reason: str = ""
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SetupClassification:
    setup_type: str
    setup_type_reason: str
    setup_priority: int = 50
    setup_family: str = "monitoring"
    setup_stage: str = "monitoring"
    setup_actionability: str = "monitor_only"
    setup_quality_score: float = 50.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class EntryZone:
    ideal_entry_low: float | None = None
    ideal_entry_high: float | None = None
    ideal_entry_mid: float | None = None
    entry_style: str = "Balanced Entry"
    entry_note: str = ""
    trigger_price: float | None = None
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TargetLevels:
    target_1: float | None = None
    target_2: float | None = None
    stretch_target: float | None = None
    target_methodology: str = ""
    recovery_trigger: float | None = None
    deterioration_trigger: float | None = None
    downside_watch_level: float | None = None
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class InvalidationLevel:
    invalidation_level: float | None = None
    invalidation_reason: str = ""
    risk_warning: str = ""
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class RiskRewardProfile:
    risk_per_share: float | None = None
    reward_to_target_1: float | None = None
    reward_to_target_2: float | None = None
    reward_to_stretch_target: float | None = None
    reward_risk_target_1: float | None = None
    reward_risk_target_2: float | None = None
    reward_risk_stretch: float | None = None
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ResearchPlanCard:
    ticker: str
    company_name: str = ""
    generated_at: str = ""
    plan_status: str = "unavailable"
    plan_status_detail: str = "Plan Unavailable"
    plan_status_reason: str = ""
    plan_distance_from_entry_pct: float | None = None
    plan_distance_from_entry_atr: float | None = None
    is_current_price_inside_entry_zone: bool = False
    is_current_price_above_entry_zone: bool = False
    is_current_price_below_entry_zone: bool = False
    plan_validation_status: str = "not_validated"
    plan_geometry_note: str = ""
    high_rr_sanity_warning: bool = False
    low_rr_warning: bool = False
    signal: str = ""
    signal_display: str = ""
    setup_type: str = ""
    setup_family: str = "monitoring"
    setup_stage: str = "monitoring"
    setup_actionability: str = "monitor_only"
    setup_type_reason: str = ""
    setup_quality_score: float | None = None
    current_price: float | None = None
    price_date: str | None = None
    price_freshness: str = "unknown"
    price_history_days: int = 0
    ideal_entry_low: float | None = None
    ideal_entry_high: float | None = None
    ideal_entry_mid: float | None = None
    entry_style: str = ""
    entry_note: str = ""
    trigger_price: float | None = None
    target_1: float | None = None
    target_2: float | None = None
    stretch_target: float | None = None
    target_methodology: str = ""
    recovery_trigger: float | None = None
    deterioration_trigger: float | None = None
    downside_watch_level: float | None = None
    invalidation_level: float | None = None
    invalidation_reason: str = ""
    risk_per_share: float | None = None
    reward_risk_target_1: float | None = None
    reward_risk_target_2: float | None = None
    reward_risk_stretch: float | None = None
    atr_value: float | None = None
    atr_percent: float | None = None
    entry_to_invalidation_atr: float | None = None
    entry_to_target_1_atr: float | None = None
    entry_to_target_2_atr: float | None = None
    current_to_entry_atr: float | None = None
    current_to_target_1_atr: float | None = None
    current_to_invalidation_atr: float | None = None
    stop_distance_percent: float | None = None
    target_1_distance_percent: float | None = None
    target_2_distance_percent: float | None = None
    atr_check_label: str = "Unknown"
    atr_check_score: float | None = None
    atr_check_bullets: list[str] = field(default_factory=list)
    atr_warnings: list[str] = field(default_factory=list)
    volume_confirmation_label: str = "Unknown"
    volume_confirmation_score: float | None = None
    volume_confirmation_bullets: list[str] = field(default_factory=list)
    volume_confirmation_warnings: list[str] = field(default_factory=list)
    relative_strength_label: str = "Unknown"
    relative_strength_score: float | None = None
    relative_strength_bullets: list[str] = field(default_factory=list)
    benchmark_sources: dict[str, str] = field(default_factory=dict)
    missing_benchmark_warnings: list[str] = field(default_factory=list)
    rr_from_entry_low_to_target_1: float | None = None
    rr_from_entry_low_to_target_2: float | None = None
    rr_from_entry_mid_to_target_1: float | None = None
    rr_from_entry_mid_to_target_2: float | None = None
    rr_from_entry_high_to_target_1: float | None = None
    rr_from_entry_high_to_target_2: float | None = None
    rr_from_current_price_to_target_1: float | None = None
    rr_from_current_price_to_target_2: float | None = None
    rr_from_trigger_price_to_target_1: float | None = None
    rr_from_trigger_price_to_target_2: float | None = None
    best_rr_reference: str = ""
    worst_rr_reference: str = ""
    current_price_rr_label: str = "Unknown"
    entry_zone_rr_label: str = "Unknown"
    reward_risk_warning: str = ""
    plan_actionability_label: str = "Unavailable"
    plan_actionability_reason: str = ""
    actionability_bullets: list[str] = field(default_factory=list)
    active_now_boolean: bool = False
    trend_support_bullets: list[str] = field(default_factory=list)
    entry_support_bullets: list[str] = field(default_factory=list)
    confirmation_bullets: list[str] = field(default_factory=list)
    risk_bullets: list[str] = field(default_factory=list)
    reward_risk_bullets: list[str] = field(default_factory=list)
    time_horizon: str = "Needs manual timing review"
    thesis_headline: str = ""
    thesis_confidence: str = "Limited"
    thesis_bullets: list[str] = field(default_factory=list)
    technical_readout_bullets: list[str] = field(default_factory=list)
    main_risk_bullets: list[str] = field(default_factory=list)
    research_invalidation_bullets: list[str] = field(default_factory=list)
    next_check_bullets: list[str] = field(default_factory=list)
    caution_bullets: list[str] = field(default_factory=list)
    catalyst_context: dict[str, Any] = field(default_factory=dict)
    technical_context: dict[str, Any] = field(default_factory=dict)
    freshness_context: dict[str, Any] = field(default_factory=dict)
    source_paths: dict[str, str] = field(default_factory=dict)
    provider_calls_made: int = 0
    fmp_calls_made: int = 0
    local_only_mode: bool = True
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ResearchPlanSummary:
    generated_at: str
    research_plan_system_name: str
    enabled: bool
    mode: str
    provider_calls_made: int
    fmp_calls_made: int
    local_only_mode: bool
    candidates_requested: int = 0
    plans_generated: int = 0
    plans_unavailable: int = 0
    stale_plans: int = 0
    risk_only_cards: int = 0
    buy_plan_count: int = 0
    watch_plan_count: int = 0
    sell_review_plan_count: int = 0
    needs_review_plan_count: int = 0
    average_reward_risk_target_2: float | None = None
    warning_count: int = 0
    error_count: int = 0
    invalid_plan_count: int = 0
    valid_with_warnings_count: int = 0
    research_setup_quality_status: str = "unknown"
    output_paths: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ResearchPlanRunResult:
    generated_at: str
    enabled: bool
    mode: str
    cards: list[dict[str, Any]] = field(default_factory=list)
    summary: dict[str, Any] = field(default_factory=dict)
    output_paths: dict[str, str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
