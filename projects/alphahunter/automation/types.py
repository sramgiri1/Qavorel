"""Shared dataclasses for AlphaHunter pre-market automation."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class CommandResult:
    success: bool
    exit_code: int | None
    stdout: str
    stderr: str
    started_at: str
    finished_at: str
    duration_seconds: float
    error_message: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class EmailResult:
    success: bool
    dry_run: bool
    sent: bool
    error_message: str | None = None
    missing_environment: list[str] = field(default_factory=list)
    subject: str | None = None
    recipient: str | None = None
    warnings: list[str] = field(default_factory=list)
    skipped_attachments: list[str] = field(default_factory=list)
    attached_attachments: list[str] = field(default_factory=list)
    inline_images: list[str] = field(default_factory=list)
    html_sent: bool = False
    plain_text_fallback_included: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AutomationLog:
    automation_name: str
    started_at: str
    finished_at: str
    timezone: str
    date: str
    is_trading_day: bool
    skip_reason: str | None
    scanner_command: str
    scanner_success: bool
    scanner_exit_code: int | None
    scanner_duration_seconds: float | None
    report_paths: dict[str, str]
    email_enabled: bool
    email_dry_run: bool
    email_sent: bool
    email_error: str | None
    status: str
    warnings: list[str]
    errors: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
