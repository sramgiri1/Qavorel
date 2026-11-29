"""Typed objects for M8 Smart Alerts."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal


AlertSeverity = Literal["critical", "important", "watch", "info"]
AlertAction = Literal[
    "review_report",
    "inspect_risk_flags",
    "verify_data_quality",
    "check_earnings_date",
    "check_recent_news",
    "review_outcome_history",
    "monitor_only",
]


@dataclass
class AlertConfig:
    schema_version: str
    alert_name: str
    enabled: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AlertCandidateContext:
    ticker: str
    company_name: str
    current_rank: int | None = None
    previous_rank: int | None = None
    brain_v2_score: float | None = None
    previous_brain_v2_score: float | None = None
    score_change: float | None = None
    rank_change: float | None = None
    confidence: float | None = None
    confidence_change: float | None = None
    data_quality: float | None = None
    data_quality_change: float | None = None
    risk_flags: list[str] = field(default_factory=list)
    bucket_names: list[str] = field(default_factory=list)
    flags: dict[str, Any] = field(default_factory=dict)
    relative_volume_30d: float | None = None
    outcome_context: dict[str, Any] = field(default_factory=dict)
    missing_data: list[str] = field(default_factory=list)
    source_paths: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AlertRecord:
    alert_id: str
    alert_type: str
    ticker: str
    company_name: str
    generated_at: str
    severity: AlertSeverity
    priority_score: float
    title: str
    summary: str
    reason: str
    supporting_fields: dict[str, Any]
    current_rank: int | None
    previous_rank: int | None
    brain_v2_score: float | None
    previous_brain_v2_score: float | None
    score_change: float | None
    confidence: float | None
    data_quality: float | None
    risk_flags: list[str]
    bucket_names: list[str]
    outcome_context: dict[str, Any]
    source_paths: dict[str, str]
    recommended_review_action: AlertAction
    suppressed: bool = False
    suppression_reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AlertRuleResult:
    rule_name: str
    alerts: list[AlertRecord]

    def to_dict(self) -> dict[str, Any]:
        return {"rule_name": self.rule_name, "alerts": [alert.to_dict() for alert in self.alerts]}


@dataclass
class AlertSummary:
    generated_at: str
    alert_name: str
    total_alerts: int
    unsuppressed_alerts: int
    suppressed_alerts: int
    critical_count: int
    important_count: int
    watch_count: int
    info_count: int
    alert_counts_by_type: dict[str, int]
    top_alerts: list[dict[str, Any]]
    warnings: list[str]
    errors: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AlertRunResult:
    generated_at: str
    alert_name: str
    alerts: list[dict[str, Any]]
    suppressed_alerts: list[dict[str, Any]]
    summary: dict[str, Any]
    output_paths: dict[str, str]
    warnings: list[str]
    errors: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AlertHistoryRecord:
    alert_id: str
    alert_type: str
    ticker: str
    company_name: str
    first_seen_at: str
    last_seen_at: str
    times_triggered: int
    last_severity: str
    highest_severity: str
    last_priority_score: float
    highest_priority_score: float
    last_summary: str
    last_supporting_fields: dict[str, Any]
    suppressed_count: int
    status: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AlertDedupResult:
    alerts: list[dict[str, Any]]
    suppressed_alerts: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AlertWarning:
    message: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AlertError:
    message: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

