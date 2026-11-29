"""Types for Qavorel earnings-calendar universe mode."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from typing import Any, Literal

ReportTime = Literal["premarket", "afterhours", "unknown"]


@dataclass
class EarningsEvent:
    ticker: str
    company_name: str
    report_date: date
    report_time: ReportTime
    eps_estimate: float | None = None
    revenue_estimate: float | None = None
    source: str = "nasdaq"
    raw_report_time: str | None = None
    source_confidence: str = "unknown"
    fetched_at: datetime | None = None
    timezone: str = "America/New_York"
    source_url: str | None = None
    exchange: str | None = None
    market_cap: float | None = None
    last_price: float | None = None
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["report_date"] = self.report_date.isoformat()
        if self.fetched_at:
            payload["fetched_at"] = self.fetched_at.replace(microsecond=0).isoformat()
        return payload

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "EarningsEvent":
        data = dict(payload)
        if isinstance(data.get("report_date"), str):
            data["report_date"] = date.fromisoformat(data["report_date"])
        if isinstance(data.get("fetched_at"), str):
            data["fetched_at"] = datetime.fromisoformat(data["fetched_at"].replace("Z", "+00:00"))
        fields = set(cls.__dataclass_fields__)
        return cls(**{key: value for key, value in data.items() if key in fields})


@dataclass
class EarningsSourceResult:
    source: str
    success: bool
    events: list[EarningsEvent] = field(default_factory=list)
    raw_payload: Any = None
    source_url: str | None = None
    http_status: int | None = None
    content_type: str | None = None
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "success": self.success,
            "events": [event.to_dict() for event in self.events],
            "raw_payload": self.raw_payload,
            "source_url": self.source_url,
            "http_status": self.http_status,
            "content_type": self.content_type,
            "errors": self.errors,
            "warnings": self.warnings,
        }

