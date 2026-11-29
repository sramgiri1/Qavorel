"""Dataclasses for AlphaHunter operational monitoring."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal


HealthStatus = Literal["healthy", "warning", "degraded", "failed", "unknown"]


@dataclass
class OpsWarning:
    code: str
    message: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class OpsError:
    code: str
    message: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class StepStatus:
    step_name: str
    status: str
    started_at: str | None = None
    finished_at: str | None = None
    duration_seconds: float | None = None
    expected_output_paths: list[str] = field(default_factory=list)
    missing_output_paths: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class LockStatus:
    status: str
    lock_file: str
    acquired: bool = False
    active_pid: int | None = None
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class StaleReportResult:
    status: HealthStatus
    files: list[dict[str, Any]]
    missing_required_outputs: list[str] = field(default_factory=list)
    stale_required_outputs: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ProviderHealthResult:
    status: HealthStatus
    providers_available: list[str] = field(default_factory=list)
    ticker_failure_rate: float | None = None
    low_quality_rate: float | None = None
    provider_conflict_count: int = 0
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class EmailHealthResult:
    status: HealthStatus
    email_sent: bool = False
    email_dry_run: bool = False
    email_error: str | None = None
    html_sent: bool = False
    plain_text_fallback_included: bool = False
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DigestHealthResult:
    status: HealthStatus
    html_exists: bool = False
    text_exists: bool = False
    json_exists: bool = False
    safety_status: str | None = None
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class RetryResult:
    status: str
    attempts: int = 0
    recovered: bool = False
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class FailureNotification:
    sent: bool
    subject: str
    dry_run: bool = False
    error_message: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class OpsRunResult:
    generated_at: str
    overall_status: HealthStatus
    scanner_status: str
    automation_status: str
    email_status: HealthStatus
    digest_status: HealthStatus
    provider_status: HealthStatus
    stale_report_status: HealthStatus
    lock_status: str
    retry_status: str
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    manual_attention_required: bool = False
    output_paths: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
