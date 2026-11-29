"""Shared provider result and metadata types for AlphaHunter."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class ProviderStatus(str, Enum):
    SUCCESS = "success"
    PARTIAL = "partial"
    NO_DATA = "no_data"
    PROVIDER_ERROR = "provider_error"
    VALIDATION_ERROR = "validation_error"
    NOT_IMPLEMENTED = "not_implemented"
    RATE_LIMITED = "rate_limited"
    UNAUTHORIZED = "unauthorized"
    UNKNOWN_ERROR = "unknown_error"


class ProviderCapability(str, Enum):
    COMPANY_PROFILE = "company_profile"
    SECURITY = "security"
    PRICE_HISTORY = "price_history"
    QUARTERLY_FUNDAMENTALS = "quarterly_fundamentals"
    ANNUAL_FUNDAMENTALS = "annual_fundamentals"
    EARNINGS_EVENTS = "earnings_events"
    EARNINGS_TRANSCRIPTS = "earnings_transcripts"
    NEWS = "news"
    ANALYST_EVENTS = "analyst_events"
    INSTITUTIONAL_HOLDINGS = "institutional_holdings"
    INSIDER_TRANSACTIONS = "insider_transactions"


@dataclass(frozen=True)
class ProviderMetadata:
    provider_name: str
    display_name: str
    supports_live_data: bool
    requires_api_key: bool
    capabilities: tuple[ProviderCapability, ...]
    notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class ProviderRequest:
    capability: ProviderCapability
    symbol: str
    start_date: str | None = None
    end_date: str | None = None
    parameters: dict[str, Any] = field(default_factory=dict)


@dataclass
class ProviderResult:
    success: bool
    status: ProviderStatus
    provider_name: str
    data: Any
    errors: list[str]
    warnings: list[str]
    fetched_at: str
    source_reference: dict[str, Any] | None
    confidence: float
    data_quality: dict[str, Any] | None
    raw_record_count: int
    normalized_record_count: int
    request: ProviderRequest | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "success": self.success,
            "status": self.status.value,
            "provider_name": self.provider_name,
            "data": self.data,
            "errors": self.errors,
            "warnings": self.warnings,
            "fetched_at": self.fetched_at,
            "source_reference": self.source_reference,
            "confidence": self.confidence,
            "data_quality": self.data_quality,
            "raw_record_count": self.raw_record_count,
            "normalized_record_count": self.normalized_record_count,
            "request": None
            if self.request is None
            else {
                "capability": self.request.capability.value,
                "symbol": self.request.symbol,
                "start_date": self.request.start_date,
                "end_date": self.request.end_date,
                "parameters": self.request.parameters,
            },
        }


ALL_CAPABILITIES = tuple(ProviderCapability)
