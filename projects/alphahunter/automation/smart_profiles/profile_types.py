"""Types for Qavorel smart profile resolution."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class LiveTradeSafetyConfig:
    live_trading_enabled: bool = False
    live_canary_enabled: bool = False
    live_multi_order_enabled: bool = False
    max_live_orders_per_day: int = 0
    max_live_notional_per_order: float = 0.0
    max_live_notional_per_day: float = 0.0
    max_position_weight: float = 0.0
    allowed_order_types: list[str] = field(default_factory=lambda: ["LIMIT"])
    allow_market_orders: bool = False
    allow_options: bool = False
    allow_short_selling: bool = False
    require_manual_confirmation_phrase: bool = True
    require_production_preview_success: bool = True
    require_post_place_reconciliation: bool = True
    require_order_status_reconciliation: bool = True
    require_position_reconciliation: bool = True
    kill_switch_enabled: bool = True
    emergency_exit_only_same_day: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SmartProfile:
    profile_name: str
    profile_version: str
    description: str
    execution_mode: str
    broker_environment: str
    universe_mode: str
    requested_counts: dict[str, Any] = field(default_factory=dict)
    provider_defaults: dict[str, Any] = field(default_factory=dict)
    quote_defaults: dict[str, Any] = field(default_factory=dict)
    news_defaults: dict[str, Any] = field(default_factory=dict)
    sentiment_defaults: dict[str, Any] = field(default_factory=dict)
    earnings_defaults: dict[str, Any] = field(default_factory=dict)
    fill_defaults: dict[str, Any] = field(default_factory=dict)
    email_defaults: dict[str, Any] = field(default_factory=dict)
    report_defaults: dict[str, Any] = field(default_factory=dict)
    order_defaults: dict[str, Any] = field(default_factory=dict)
    safety_requirements: dict[str, Any] = field(default_factory=dict)
    confirmation_requirements: dict[str, Any] = field(default_factory=dict)
    locked: bool = False
    lock_reason: str = ""
    allowed_overrides: list[str] = field(default_factory=list)
    blocked_overrides: list[str] = field(default_factory=list)
    expanded_flags: dict[str, Any] = field(default_factory=dict)
    live_safety: LiveTradeSafetyConfig = field(default_factory=LiveTradeSafetyConfig)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["live_safety"] = self.live_safety.to_dict()
        return data


@dataclass
class SmartProfileResolution:
    selected_profile: str
    profile: SmartProfile
    execution_mode: str
    broker_environment: str
    expanded_flags: dict[str, Any]
    provider_plan: dict[str, Any]
    news_plan: dict[str, Any]
    sentiment_plan: dict[str, Any]
    quote_plan: dict[str, Any]
    order_plan: dict[str, Any]
    confirmation_requirements: dict[str, Any]
    safety_requirements: dict[str, Any]
    blocked_overrides: list[dict[str, Any]] = field(default_factory=list)
    user_overrides: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    live_locked: bool = False
    downgraded_to_profile: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["profile"] = self.profile.to_dict()
        return data
