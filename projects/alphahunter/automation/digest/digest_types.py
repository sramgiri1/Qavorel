"""Dataclasses used by the polished email digest."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class DigestWarning:
    code: str
    message: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DigestError:
    code: str
    message: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class EmailDigestConfig:
    digest_name: str
    enabled: bool
    timezone: str
    input_files: dict[str, str]
    output: dict[str, str]
    sections: dict[str, bool]
    limits: dict[str, int]
    email: dict[str, Any]
    safety: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DigestCandidate:
    ticker: str
    company_name: str = ""
    score: float | None = None
    brain_v2_score: float | None = None
    confidence: float | None = None
    confidence_percent: float | None = None
    confidence_band: str | None = None
    confidence_explanation: str = ""
    rank: int | None = None
    bucket_names: list[str] = field(default_factory=list)
    main_reason: str = ""
    main_risk: str = ""
    risk_flags: list[str] = field(default_factory=list)
    missing_data: list[str] = field(default_factory=list)
    tailwind_category: str | None = None
    score_change: float | None = None
    relative_volume: float | None = None
    return_3m: float | None = None
    data_quality: float | None = None
    data_quality_percent: float | None = None
    signal_reliability_percent: float | None = None
    provider_quality_band: str | None = None
    source_paths: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DigestAlert:
    ticker: str
    company_name: str = ""
    alert_type: str = ""
    severity: str = "info"
    priority_score: float | None = None
    title: str = ""
    summary: str = ""
    reason: str = ""
    recommended_review_action: str = "review_report"
    source_paths: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DigestReviewItem:
    ticker: str
    company_name: str = ""
    priority_score: float | None = None
    reason: str = ""
    bucket_names: list[str] = field(default_factory=list)
    key_risk: str = ""
    recommended_review_action: str = "review_report"
    outcome_context: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DigestStatus:
    generated_at: str
    scanner_status: str = "unknown"
    automation_status: str = "unknown"
    universe_scanned: int | None = None
    candidates_scored: int | None = None
    top_25_count: int = 0
    alert_count: int = 0
    critical_alert_count: int = 0
    important_alert_count: int = 0
    review_queue_count: int = 0
    provider_status: str = "unknown"
    backtest_status: str = "unknown"
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DigestBacktestSnapshot:
    strategy_count: int = 0
    completed_candidate_windows: int = 0
    pending_candidate_windows: int = 0
    best_strategy_5d: str | None = None
    best_strategy_21d: str | None = None
    sample_size_warnings: list[str] = field(default_factory=list)
    confidence_filter_summary: dict[str, Any] = field(default_factory=dict)
    high_risk_filter_summary: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DigestProviderQuality:
    primary_provider: str = "unknown"
    fmp_status: str = "unknown"
    fallback_count: int = 0
    missing_fundamentals_count: int = 0
    provider_conflict_count: int = 0
    data_quality_distribution: dict[str, int] = field(default_factory=dict)
    status: str = "unknown"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DigestSection:
    section_id: str
    title: str
    kind: str
    items: list[dict[str, Any]] = field(default_factory=list)
    summary: dict[str, Any] = field(default_factory=dict)
    empty_message: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DigestDataBundle:
    generated_at: str
    status: DigestStatus
    alerts: list[DigestAlert] = field(default_factory=list)
    review_queue: list[DigestReviewItem] = field(default_factory=list)
    candidates: list[DigestCandidate] = field(default_factory=list)
    backtest: DigestBacktestSnapshot = field(default_factory=DigestBacktestSnapshot)
    provider_quality: DigestProviderQuality = field(default_factory=DigestProviderQuality)
    raw: dict[str, Any] = field(default_factory=dict)
    report_paths: dict[str, str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DigestRenderResult:
    html: str
    text: str
    json_payload: dict[str, Any]
    subject: str
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DigestBuildResult:
    success: bool
    subject: str
    html_path: str | None
    text_path: str | None
    json_path: str | None
    interactive_report_path: str | None
    preview_path: str | None
    safety_status: str
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    html: str = ""
    text: str = ""
    inline_images: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload.pop("html", None)
        payload.pop("text", None)
        return payload
