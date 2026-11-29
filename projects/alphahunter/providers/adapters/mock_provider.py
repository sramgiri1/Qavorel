"""Offline mock provider backed by local fixture files."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable
from datetime import date, timedelta

from base_provider import AlphaHunterProvider
from normalization.normalizer import AlphaHunterNormalizer
from provider_types import ALL_CAPABILITIES, ProviderCapability, ProviderResult


class MockProvider(AlphaHunterProvider):
    provider_name = "mock"
    display_name = "Mock Provider"
    capabilities = ALL_CAPABILITIES
    supports_live_data = False
    requires_api_key = False

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        super().__init__(config)
        default_fixture_dir = Path(__file__).resolve().parents[1] / "fixtures"
        self.fixture_dir = Path(self.config.get("fixture_dir", default_fixture_dir))
        extra_fixture_dir = self.config.get("extra_fixture_dir")
        self.extra_fixture_dir = Path(extra_fixture_dir) if extra_fixture_dir else None
        self.normalizer = AlphaHunterNormalizer(provider_name=self.provider_name)

    def get_company_profile(self, symbol: str) -> ProviderResult:
        raw = self._find_symbol_record("mock_company_profile.json", "mock_universe_company_profiles.json", symbol)
        if raw is None:
            return self.normalizer.no_data_result(ProviderCapability.COMPANY_PROFILE, symbol)
        normalized = self.normalizer.normalize_company_profile(raw)
        return self.normalizer.result_for(
            capability=ProviderCapability.COMPANY_PROFILE,
            symbol=symbol,
            raw_payload=raw,
            normalized_data=normalized,
        )

    def get_security(self, symbol: str) -> ProviderResult:
        raw = self._find_symbol_record("mock_security.json", "mock_universe_securities.json", symbol)
        if raw is None:
            return self.normalizer.no_data_result(ProviderCapability.SECURITY, symbol)
        normalized = self.normalizer.normalize_security(raw)
        return self.normalizer.result_for(
            capability=ProviderCapability.SECURITY,
            symbol=symbol,
            raw_payload=raw,
            normalized_data=normalized,
        )

    def get_price_history(self, symbol: str, start_date: str, end_date: str) -> ProviderResult:
        records = self._filter_symbol_and_date(
            self._load_daily_price_records(),
            symbol,
            date_field="date",
            start_date=start_date,
            end_date=end_date,
        )
        if not records:
            return self.normalizer.no_data_result(ProviderCapability.PRICE_HISTORY, symbol)
        normalized = [self.normalizer.normalize_daily_price(record) for record in records]
        return self.normalizer.result_for(
            capability=ProviderCapability.PRICE_HISTORY,
            symbol=symbol,
            start_date=start_date,
            end_date=end_date,
            raw_payload=records,
            normalized_data=normalized,
        )

    def get_quarterly_fundamentals(self, symbol: str) -> ProviderResult:
        return self._list_result(
            symbol,
            ProviderCapability.QUARTERLY_FUNDAMENTALS,
            "mock_quarterly_fundamentals.json",
            self.normalizer.normalize_quarterly_fundamentals,
        )

    def get_annual_fundamentals(self, symbol: str) -> ProviderResult:
        return self._list_result(
            symbol,
            ProviderCapability.ANNUAL_FUNDAMENTALS,
            "mock_annual_fundamentals.json",
            self.normalizer.normalize_annual_fundamentals,
        )

    def get_earnings_events(self, symbol: str) -> ProviderResult:
        return self._list_result(
            symbol,
            ProviderCapability.EARNINGS_EVENTS,
            "mock_earnings_events.json",
            self.normalizer.normalize_earnings_event,
        )

    def get_earnings_transcripts(self, symbol: str) -> ProviderResult:
        return self._list_result(
            symbol,
            ProviderCapability.EARNINGS_TRANSCRIPTS,
            "mock_earnings_transcripts.json",
            self.normalizer.normalize_earnings_transcript,
        )

    def get_news(self, symbol: str, start_date: str, end_date: str) -> ProviderResult:
        records = self._filter_symbol_and_date(
            self._load_list("mock_news_events.json"),
            symbol,
            date_field="publishedAt",
            start_date=start_date,
            end_date=end_date,
        )
        if not records:
            return self.normalizer.no_data_result(ProviderCapability.NEWS, symbol)
        normalized = [self.normalizer.normalize_news_event(record) for record in records]
        return self.normalizer.result_for(
            capability=ProviderCapability.NEWS,
            symbol=symbol,
            start_date=start_date,
            end_date=end_date,
            raw_payload=records,
            normalized_data=normalized,
        )

    def get_analyst_events(self, symbol: str) -> ProviderResult:
        return self._list_result(
            symbol,
            ProviderCapability.ANALYST_EVENTS,
            "mock_analyst_events.json",
            self.normalizer.normalize_analyst_event,
        )

    def get_institutional_holdings(self, symbol: str) -> ProviderResult:
        return self._list_result(
            symbol,
            ProviderCapability.INSTITUTIONAL_HOLDINGS,
            "mock_institutional_holdings.json",
            self.normalizer.normalize_institutional_holding,
        )

    def get_insider_transactions(self, symbol: str) -> ProviderResult:
        return self._list_result(
            symbol,
            ProviderCapability.INSIDER_TRANSACTIONS,
            "mock_insider_transactions.json",
            self.normalizer.normalize_insider_transaction,
        )

    def debug_raw_fixture(self, fixture_name: str) -> Any:
        """Return raw fixture data for debugging only; downstream systems should not use this."""
        return self._load_json(fixture_name)

    def _list_result(
        self,
        symbol: str,
        capability: ProviderCapability,
        fixture_name: str,
        normalizer: Callable[[dict[str, Any]], dict[str, Any]],
    ) -> ProviderResult:
        extra_records = [
            record
            for record in self._load_extra_list(self._extra_alias(fixture_name))
            if record.get("symbol") == symbol
        ]
        records = extra_records or [
            record for record in self._load_list(fixture_name) if record.get("symbol") == symbol
        ]
        if not records:
            return self.normalizer.no_data_result(capability, symbol)
        normalized = [normalizer(record) for record in records]
        return self.normalizer.result_for(
            capability=capability,
            symbol=symbol,
            raw_payload=records,
            normalized_data=normalized,
        )

    def _filter_symbol_and_date(
        self,
        records: list[dict[str, Any]],
        symbol: str,
        *,
        date_field: str,
        start_date: str,
        end_date: str,
    ) -> list[dict[str, Any]]:
        return [
            record
            for record in records
            if record.get("symbol") == symbol
            and start_date <= record[date_field][:10] <= end_date
        ]

    def _load_object(self, fixture_name: str) -> dict[str, Any]:
        payload = self._load_json(fixture_name)
        if not isinstance(payload, dict):
            raise ValueError(f"Fixture must contain an object: {fixture_name}")
        return payload

    def _load_list(self, fixture_name: str) -> list[dict[str, Any]]:
        payload = self._load_json(fixture_name)
        if not isinstance(payload, list):
            raise ValueError(f"Fixture must contain a list: {fixture_name}")
        return payload

    def _load_json(self, fixture_name: str) -> Any:
        path = self.fixture_dir / fixture_name
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)

    def _find_symbol_record(
        self,
        primary_fixture_name: str,
        extra_fixture_name: str,
        symbol: str,
    ) -> dict[str, Any] | None:
        candidates: list[dict[str, Any]] = []
        primary_payload = self._load_json(primary_fixture_name)
        candidates.extend(self._load_extra_list(self._extra_alias(primary_fixture_name)))
        candidates.extend(primary_payload if isinstance(primary_payload, list) else [primary_payload])
        candidates.extend(self._load_extra_list(extra_fixture_name))
        for record in candidates:
            if record.get("symbol") == symbol:
                return record
        return None

    def _load_extra_list(self, fixture_name: str) -> list[dict[str, Any]]:
        if self.extra_fixture_dir is None:
            return []
        path = self.extra_fixture_dir / fixture_name
        if not path.exists():
            return []
        with path.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)
        if not isinstance(payload, list):
            raise ValueError(f"Extra fixture must contain a list: {fixture_name}")
        return payload

    def _load_daily_price_records(self) -> list[dict[str, Any]]:
        records = self._load_list("mock_daily_prices.json")
        for record in self._load_extra_list("mock_universe_daily_prices.json"):
            if "tradingDays" in record:
                records.extend(self._expand_daily_price_series(record))
            else:
                records.append(record)
        signal_records = self._load_extra_list("mock_signal_input_prices.json")
        signal_symbols = {record.get("symbol") for record in signal_records}
        if signal_symbols:
            records = [record for record in records if record.get("symbol") not in signal_symbols]
        for record in signal_records:
            if "tradingDays" in record:
                records.extend(self._expand_daily_price_series(record))
            else:
                records.append(record)
        return records

    def _extra_alias(self, fixture_name: str) -> str:
        aliases = {
            "mock_company_profile.json": "mock_signal_input_company.json",
            "mock_security.json": "mock_signal_input_security.json",
            "mock_quarterly_fundamentals.json": "mock_signal_input_quarterly_fundamentals.json",
            "mock_annual_fundamentals.json": "mock_signal_input_annual_fundamentals.json",
        }
        return aliases.get(fixture_name, fixture_name)

    def _expand_daily_price_series(self, series: dict[str, Any]) -> list[dict[str, Any]]:
        end = date.fromisoformat(series["endDate"])
        dates: list[date] = []
        current = end
        while len(dates) < series["tradingDays"]:
            if current.weekday() < 5:
                dates.append(current)
            current -= timedelta(days=1)
        dates.reverse()

        records: list[dict[str, Any]] = []
        for index, day in enumerate(dates):
            close = series.get("close", 10.0)
            volume = series.get("volume", 1000000)
            records.append(
                {
                    "symbol": series["symbol"],
                    "date": day.isoformat(),
                    "currency": series.get("currency", "USD"),
                    "open": series.get("open", close),
                    "high": series.get("high", close),
                    "low": series.get("low", close),
                    "close": close,
                    "adjustedClose": series.get("adjustedClose", close),
                    "volume": volume,
                    "dollarVolume": series.get("dollarVolume", close * volume),
                    "splitAdjusted": series.get("splitAdjusted", True),
                    "dividendAdjusted": series.get("dividendAdjusted", True),
                    "confidence": series.get("confidence", 0.9),
                    "fetched_at": series.get("fetched_at", "2026-05-30T14:02:00Z"),
                    "source": {
                        "source_id": f"{series.get('source_id', 'mock_universe_price')}_{series['symbol']}_{index + 1}",
                        "source_type": "exchange_data",
                        "retrieved_at": series.get("fetched_at", "2026-05-30T14:02:00Z"),
                        "title": f"Mock universe daily price {series['symbol']} {day.isoformat()}",
                        "reliability_score": series.get("confidence", 0.9),
                        "notes": ["Mock fixture data for provider contract testing."],
                    },
                }
            )
        return records
