"""Provider registry for the nightly scanner fallback layer."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import NIGHTLY_DIR, resolve_path
from .etrade_quote_provider import ETradeQuoteProvider
from .env_loader import load_provider_env
from .finnhub_provider import FinnhubProvider
from .fmp_provider import FMPProvider
from .polygon_provider import PolygonProvider
from .yfinance_provider import YFinanceProvider

DEFAULT_PROVIDER_CONFIG_PATH = NIGHTLY_DIR / "config" / "provider_config.example.json"


PROVIDER_CLASSES = {
    "etrade": ETradeQuoteProvider,
    "yfinance": YFinanceProvider,
    "fmp": FMPProvider,
    "finnhub": FinnhubProvider,
    "polygon": PolygonProvider,
}


def load_provider_config(path: str | Path = DEFAULT_PROVIDER_CONFIG_PATH) -> dict[str, Any]:
    with resolve_path(path).open("r", encoding="utf-8") as handle:
        config = json.load(handle)
    config["_provider_config_path"] = str(resolve_path(path))
    return config


class ProviderRegistry:
    def __init__(self, provider_config: dict[str, Any]) -> None:
        self.provider_config = provider_config
        env_names = [
            settings.get("api_key_env")
            for settings in provider_config.get("enabled_providers", {}).values()
            if settings.get("api_key_env")
        ]
        load_provider_env(env_names)
        self.providers = {}
        for name, provider_settings in provider_config.get("enabled_providers", {}).items():
            provider_class = PROVIDER_CLASSES.get(name)
            if provider_class and provider_settings.get("enabled", False):
                self.providers[name] = provider_class(provider_settings, provider_config)

    def list_providers(self) -> list[str]:
        return sorted(self.providers)

    def get_provider(self, name: str):
        return self.providers[name]

    def available_providers(self) -> list[str]:
        return [name for name, provider in self.providers.items() if provider.is_available]

    def ordered_provider_names(self, forced_provider: str | None = None) -> list[str]:
        if forced_provider:
            return [forced_provider] if forced_provider in self.providers else []
        primary = self.provider_config.get("primary_provider")
        fallbacks = self.provider_config.get("fallback_providers", [])
        ordered = []
        for name in [primary, *fallbacks]:
            if name and name in self.providers and name not in ordered:
                ordered.append(name)
        for name in self.providers:
            if name not in ordered:
                ordered.append(name)
        return ordered
