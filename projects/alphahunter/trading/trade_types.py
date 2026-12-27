"""Trading safety dataclasses."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class TradeCandidate:
    ticker: str
    company_name: str = ""
    sector: str = ""
    signal: str = ""
    source_universe: str = "sp500_top_picks"
    complete_research_setup: bool = False
    plan_geometry_status: str = ""
    setup_quality_score: float | None = None
    atr_check_label: str = ""
    volume_confirmation_label: str = ""
    relative_strength_label: str = ""
    reward_risk_from_current: float | None = None
    current_price: float | None = None
    ideal_entry_low: float | None = None
    ideal_entry_high: float | None = None
    invalidation_level: float | None = None
    event_risk_label: str = ""
    earnings_date: str | None = None
    stale_critical_data: bool = False
    source_record: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TradeTicket:
    ticker: str
    quantity: int
    limit_price: float
    notional: float
    side: str = "BUY"
    order_type: str = "LIMIT"
    security_type: str = "EQ"
    time_in_force: str = "GOOD_FOR_DAY"
    source_rank: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TradeEligibilityResult:
    eligible: bool
    passed: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    candidate: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TradeRiskLimitResult:
    passed: bool
    failed: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TradeLifecycleState:
    ticker: str
    state: str = "candidate"
    entry_date: str | None = None
    entry_timestamp: str | None = None
    order_id: str | None = None
    source_setup: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class EmergencyExitRequest:
    ticker: str
    reason_code: str
    manual_confirmation: str = ""
    requested_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

