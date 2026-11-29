"""Provider registry for AlphaHunter."""

from __future__ import annotations

import json
from pathlib import Path

from base_provider import AlphaHunterProvider
from provider_exceptions import ProviderConfigurationError
from provider_types import ProviderCapability


class ProviderRegistry:
    def __init__(self, default_provider_name: str = "mock") -> None:
        self._providers: dict[str, AlphaHunterProvider] = {}
        self._default_provider_name = default_provider_name

    def register_provider(self, name: str, provider_instance: AlphaHunterProvider) -> None:
        if not name:
            raise ProviderConfigurationError("Provider name cannot be empty.")
        self._providers[name] = provider_instance

    def get_provider(self, name: str) -> AlphaHunterProvider:
        try:
            return self._providers[name]
        except KeyError as exc:
            raise ProviderConfigurationError(f"Provider is not registered: {name}") from exc

    def list_providers(self) -> list[str]:
        return sorted(self._providers)

    def list_capabilities(self, provider_name: str) -> list[ProviderCapability]:
        return list(self.get_provider(provider_name).capabilities)

    def find_providers_for_capability(self, capability: ProviderCapability | str) -> list[str]:
        capability = ProviderCapability(capability)
        return sorted(
            name
            for name, provider in self._providers.items()
            if provider.supports(capability)
        )

    def get_default_provider(self) -> AlphaHunterProvider:
        return self.get_provider(self._default_provider_name)

    @property
    def default_provider_name(self) -> str:
        return self._default_provider_name

    def load_from_config(self, config_path: str | Path) -> None:
        path = Path(config_path)
        with path.open("r", encoding="utf-8") as handle:
            config = json.load(handle)
        self._default_provider_name = config.get("default_provider", self._default_provider_name)
        if "providers" not in config or not isinstance(config["providers"], dict):
            raise ProviderConfigurationError("Provider config must contain a providers object.")


def build_default_registry() -> ProviderRegistry:
    from adapters.alpha_vantage_provider import AlphaVantageProvider
    from adapters.finnhub_provider import FinnhubProvider
    from adapters.fmp_provider import FMPProvider
    from adapters.manual_csv_provider import ManualCSVProvider
    from adapters.mock_provider import MockProvider
    from adapters.polygon_provider import PolygonProvider
    from adapters.sec_provider import SECProvider

    registry = ProviderRegistry(default_provider_name="mock")
    registry.register_provider("mock", MockProvider())
    registry.register_provider("fmp", FMPProvider())
    registry.register_provider("finnhub", FinnhubProvider())
    registry.register_provider("polygon", PolygonProvider())
    registry.register_provider("alpha_vantage", AlphaVantageProvider())
    registry.register_provider("sec", SECProvider())
    registry.register_provider("manual_csv", ManualCSVProvider())
    return registry
