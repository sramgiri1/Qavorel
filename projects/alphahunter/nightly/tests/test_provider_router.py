import unittest
import tempfile
from pathlib import Path

from projects.alphahunter.nightly.providers.provider_router import ProviderRouter
from projects.alphahunter.nightly.providers.provider_types import ProviderField, ProviderResult, TickerData


class ProviderRouterTests(unittest.TestCase):
    def test_provider_router_falls_back_and_records_field_sources(self):
        router = ProviderRouter(no_cache=True)
        router.registry.providers = {
            "etrade": FakeProvider("etrade", success=False, include_history=False),
            "fmp": FakeProvider("fmp", success=False),
            "finnhub": FakeProvider("finnhub", success=True, include_history=False, price=10),
            "yfinance": FakeProvider("yfinance", success=True, include_history=True, price=10.1),
        }
        data = router.fetch_ticker("TEST")
        self.assertEqual("TEST", data.ticker)
        self.assertTrue(data.price_history)
        self.assertIn("latest_price", data.provider_sources)
        self.assertTrue(router.failures)
        self.assertTrue(router.field_sources)

    def test_provider_router_warns_on_market_cap_and_price_conflicts(self):
        router = ProviderRouter(no_cache=True)
        router.registry.providers = {
            "etrade": FakeProvider("etrade", success=True, include_history=False, price=10, market_cap=1000),
            "fmp": FakeProvider("fmp", success=True, include_history=False, price=10, market_cap=1000),
            "finnhub": FakeProvider("finnhub", success=True, include_history=True, price=12, market_cap=1300),
            "yfinance": FakeProvider("yfinance", success=True, include_history=True, price=12),
        }
        data = router.fetch_ticker("TEST")
        conflicts = data.data_quality.get("provider_conflicts", [])
        self.assertTrue(any("latest_price conflict" in item for item in conflicts))

    def test_cache_only_does_not_call_live_provider(self):
        router = ProviderRouter(provider_mode="cache-only")
        provider = FakeProvider("fmp", success=True)
        router.registry.providers = {"fmp": provider}
        with self.assertRaises(Exception):
            router.fetch_ticker("TEST")
        self.assertEqual(0, provider.calls)
        self.assertTrue(router.failures)

    def test_yfinance_only_skips_fmp(self):
        router = ProviderRouter(provider_mode="yfinance-only", no_cache=True)
        router.registry.providers = {
            "fmp": FakeProvider("fmp", success=True),
            "yfinance": FakeProvider("yfinance", success=True),
        }
        data = router.fetch_ticker("TEST")
        self.assertEqual("yfinance", data.primary_provider)
        self.assertEqual(0, router.registry.providers["fmp"].calls)

    def test_provider_runtime_logs_are_written(self):
        with tempfile.TemporaryDirectory() as tempdir:
            router = ProviderRouter(provider_mode="cache-only")
            router.registry.providers = {"fmp": FakeProvider("fmp", success=True)}
            with self.assertRaises(Exception):
                router.fetch_ticker("TEST")
            paths = router.write_provider_logs(Path(tempdir))
            self.assertTrue(paths["provider_cache_activity"].exists())
            self.assertTrue(paths["fmp_budget_usage"].exists())

    def test_provider_router_capabilities_keep_etrade_out_of_news_and_history(self):
        router = ProviderRouter(no_cache=True)
        router.registry.providers = {
            "etrade": FakeProvider("etrade", success=True, include_history=False),
            "fmp": FakeProvider("fmp", success=True),
            "yfinance": FakeProvider("yfinance", success=True),
        }
        self.assertEqual(router.provider_order_for("quote")[:3], ["etrade", "yfinance", "fmp"])
        self.assertNotIn("etrade", router.provider_order_for("news"))
        self.assertNotIn("etrade", router.provider_order_for("historical_ohlcv"))


class FakeProvider:
    def __init__(self, name, success=True, include_history=True, price=10.0, market_cap=1000000000):
        self.provider_name = name
        self.name = name
        self.success = success
        self.include_history = include_history
        self.price = price
        self.market_cap = market_cap
        self.is_available = True
        self.calls = 0

    def get_all_data(self, ticker, period="1y"):
        self.calls += 1
        if not self.success:
            return ProviderResult(False, self.provider_name, ticker, errors=["mock failure"])
        history = _history(self.price) if self.include_history else []
        data = TickerData(
            ticker=ticker,
            company_name="Test Systems Inc.",
            sector="Technology",
            industry="Data Infrastructure",
            latest_price=self.price,
            market_cap=self.market_cap,
            price_history=history,
            revenue_growth=0.2,
            primary_provider=self.provider_name,
        )
        data.provider_sources = {
            "latest_price": ProviderField(self.price, self.provider_name, "2026-05-30T00:00:00Z").to_dict(),
            "market_cap": ProviderField(self.market_cap, self.provider_name, "2026-05-30T00:00:00Z").to_dict(),
        }
        if history:
            data.provider_sources["price_history"] = ProviderField(history, self.provider_name, "2026-05-30T00:00:00Z").to_dict()
        return ProviderResult(True, self.provider_name, ticker, data=data)


def _history(price):
    return [{"date": f"2025-01-{(idx % 28) + 1:02d}", "close": price + idx * 0.01, "adjusted_close": price + idx * 0.01, "volume": 1000000} for idx in range(130)]


if __name__ == "__main__":
    unittest.main()
