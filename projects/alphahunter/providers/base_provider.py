"""Base provider contract for AlphaHunter data providers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any

from provider_types import (
    ALL_CAPABILITIES,
    ProviderCapability,
    ProviderMetadata,
    ProviderRequest,
    ProviderResult,
    ProviderStatus,
)


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class AlphaHunterProvider(ABC):
    """Abstract contract for normalized AlphaHunter provider adapters."""

    provider_name: str
    display_name: str
    capabilities: tuple[ProviderCapability, ...]
    supports_live_data: bool = False
    requires_api_key: bool = False

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        self.config = config or {}

    @property
    def metadata(self) -> ProviderMetadata:
        return ProviderMetadata(
            provider_name=self.provider_name,
            display_name=self.display_name,
            supports_live_data=self.supports_live_data,
            requires_api_key=self.requires_api_key,
            capabilities=self.capabilities,
            notes=tuple(self.config.get("notes", ())),
        )

    def supports(self, capability: ProviderCapability) -> bool:
        return capability in self.capabilities

    def _not_implemented_result(
        self,
        capability: ProviderCapability,
        symbol: str,
        *,
        start_date: str | None = None,
        end_date: str | None = None,
        warning: str | None = None,
    ) -> ProviderResult:
        fetched_at = utc_now()
        return ProviderResult(
            success=False,
            status=ProviderStatus.NOT_IMPLEMENTED,
            provider_name=self.provider_name,
            data=[],
            errors=[f"{self.provider_name}.{capability.value} is not implemented in Phase 2."],
            warnings=[
                warning
                or "Future live integration stub. No network calls are made in Phase 2."
            ],
            fetched_at=fetched_at,
            source_reference=None,
            confidence=0.0,
            data_quality=None,
            raw_record_count=0,
            normalized_record_count=0,
            request=ProviderRequest(capability=capability, symbol=symbol, start_date=start_date, end_date=end_date),
        )

    @abstractmethod
    def get_company_profile(self, symbol: str) -> ProviderResult:
        """Return normalized company data matching company.schema.json."""

    @abstractmethod
    def get_security(self, symbol: str) -> ProviderResult:
        """Return normalized security data matching security.schema.json."""

    @abstractmethod
    def get_price_history(self, symbol: str, start_date: str, end_date: str) -> ProviderResult:
        """Return normalized daily prices matching daily_price.schema.json."""

    @abstractmethod
    def get_quarterly_fundamentals(self, symbol: str) -> ProviderResult:
        """Return normalized quarterly fundamentals matching quarterly_fundamentals.schema.json."""

    @abstractmethod
    def get_annual_fundamentals(self, symbol: str) -> ProviderResult:
        """Return normalized annual fundamentals matching annual_fundamentals.schema.json."""

    @abstractmethod
    def get_earnings_events(self, symbol: str) -> ProviderResult:
        """Return normalized earnings events matching earnings_event.schema.json."""

    @abstractmethod
    def get_earnings_transcripts(self, symbol: str) -> ProviderResult:
        """Return normalized earnings transcripts matching earnings_transcript.schema.json."""

    @abstractmethod
    def get_news(self, symbol: str, start_date: str, end_date: str) -> ProviderResult:
        """Return normalized news events matching news_event.schema.json."""

    @abstractmethod
    def get_analyst_events(self, symbol: str) -> ProviderResult:
        """Return normalized analyst events matching analyst_event.schema.json."""

    @abstractmethod
    def get_institutional_holdings(self, symbol: str) -> ProviderResult:
        """Return normalized institutional holdings matching institutional_holding.schema.json."""

    @abstractmethod
    def get_insider_transactions(self, symbol: str) -> ProviderResult:
        """Return normalized insider transactions matching insider_transaction.schema.json."""


class FutureProviderStub(AlphaHunterProvider):
    """Base class for future live adapters that are intentionally offline in Phase 2."""

    capabilities = ALL_CAPABILITIES

    def get_company_profile(self, symbol: str) -> ProviderResult:
        return self._not_implemented_result(ProviderCapability.COMPANY_PROFILE, symbol)

    def get_security(self, symbol: str) -> ProviderResult:
        return self._not_implemented_result(ProviderCapability.SECURITY, symbol)

    def get_price_history(self, symbol: str, start_date: str, end_date: str) -> ProviderResult:
        return self._not_implemented_result(
            ProviderCapability.PRICE_HISTORY,
            symbol,
            start_date=start_date,
            end_date=end_date,
        )

    def get_quarterly_fundamentals(self, symbol: str) -> ProviderResult:
        return self._not_implemented_result(ProviderCapability.QUARTERLY_FUNDAMENTALS, symbol)

    def get_annual_fundamentals(self, symbol: str) -> ProviderResult:
        return self._not_implemented_result(ProviderCapability.ANNUAL_FUNDAMENTALS, symbol)

    def get_earnings_events(self, symbol: str) -> ProviderResult:
        return self._not_implemented_result(ProviderCapability.EARNINGS_EVENTS, symbol)

    def get_earnings_transcripts(self, symbol: str) -> ProviderResult:
        return self._not_implemented_result(ProviderCapability.EARNINGS_TRANSCRIPTS, symbol)

    def get_news(self, symbol: str, start_date: str, end_date: str) -> ProviderResult:
        return self._not_implemented_result(
            ProviderCapability.NEWS,
            symbol,
            start_date=start_date,
            end_date=end_date,
        )

    def get_analyst_events(self, symbol: str) -> ProviderResult:
        return self._not_implemented_result(ProviderCapability.ANALYST_EVENTS, symbol)

    def get_institutional_holdings(self, symbol: str) -> ProviderResult:
        return self._not_implemented_result(ProviderCapability.INSTITUTIONAL_HOLDINGS, symbol)

    def get_insider_transactions(self, symbol: str) -> ProviderResult:
        return self._not_implemented_result(ProviderCapability.INSIDER_TRANSACTIONS, symbol)
