"""Base provider interface for AlphaHunter nightly M3."""

from __future__ import annotations

from abc import ABC, abstractmethod

from .provider_types import ProviderResult


class NightlyDataProvider(ABC):
    provider_name: str = "base"

    def __init__(self, config: dict, provider_config: dict) -> None:
        self.config = config
        self.provider_config = provider_config

    @property
    def is_available(self) -> bool:
        return True

    @abstractmethod
    def get_company_profile(self, ticker: str) -> ProviderResult:
        raise NotImplementedError

    @abstractmethod
    def get_quote(self, ticker: str) -> ProviderResult:
        raise NotImplementedError

    @abstractmethod
    def get_price_history(self, ticker: str, period: str = "1y") -> ProviderResult:
        raise NotImplementedError

    @abstractmethod
    def get_fundamentals(self, ticker: str) -> ProviderResult:
        raise NotImplementedError

    @abstractmethod
    def get_all_data(self, ticker: str, period: str = "1y") -> ProviderResult:
        raise NotImplementedError

