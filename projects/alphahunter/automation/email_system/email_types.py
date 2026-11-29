"""Types for the global Qavorel email system."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


EMAIL_KINDS = {
    "sp500_research",
    "earnings_calendar",
    "sandbox_order_buy",
    "sandbox_order_sell",
    "sandbox_portfolio",
    "production_preview",
    "failure_alert",
    "profile_doctor",
    "reliability_report",
    "pre_live_evidence",
    "ticker_analysis",
}


@dataclass
class EmailSection:
    title: str
    html: str
    text: str = ""
    section_id: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class QavorelEmailContract:
    email_kind: str
    profile_name: str
    subject: str
    preheader: str
    generated_at: str
    brand_asset_role: str
    hero_title: str
    hero_subtitle: str
    summary_metrics: list[dict[str, Any]] = field(default_factory=list)
    main_sections: list[EmailSection] = field(default_factory=list)
    source_confidence: dict[str, Any] = field(default_factory=dict)
    safety_status: dict[str, Any] = field(default_factory=dict)
    report_status: dict[str, Any] = field(default_factory=dict)
    footer_disclaimer: str = ""
    test_mode: bool = False
    attachments_enabled: bool = False
    inline_images: list[dict[str, Any]] = field(default_factory=list)
    plain_text_body: str = ""
    html_body: str = ""
    quality_check: dict[str, Any] = field(default_factory=dict)
    environment: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["main_sections"] = [section.to_dict() for section in self.main_sections]
        return data
