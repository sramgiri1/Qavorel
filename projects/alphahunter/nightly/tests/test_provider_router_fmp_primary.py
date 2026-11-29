import unittest

from projects.alphahunter.nightly.providers.provider_router import ProviderRouter
from projects.alphahunter.nightly.providers.provider_types import ProviderField, ProviderResult, TickerData


class ProviderRouterFMPPrimaryTests(unittest.TestCase):
    def test_provider_router_prefers_fmp_fields_and_yfinance_history(self):
        router = ProviderRouter(no_cache=True)
        router.provider_config["primary_provider"] = "fmp"
        router.provider_config["fallback_providers"] = ["yfinance"]
        router.registry.providers = {
            "fmp": FakeProvider("fmp", price=10.0, market_cap=1000, include_history=True, revenue_growth=0.2),
            "yfinance": FakeProvider("yfinance", price=10.1, market_cap=800, include_history=True, revenue_growth=None),
        }
        data = router.fetch_ticker("TEST")
        self.assertEqual("fmp", data.provider_sources["market_cap"]["provider"])
        self.assertEqual("fmp", data.provider_sources["revenue_growth"]["provider"])
        self.assertEqual("yfinance", data.provider_sources["price_history"]["provider"])
        self.assertTrue(data.provider_conflicts)

    def test_provider_router_falls_back_when_fmp_missing_field(self):
        router = ProviderRouter(no_cache=True)
        router.provider_config["primary_provider"] = "fmp"
        router.provider_config["fallback_providers"] = ["yfinance"]
        router.registry.providers = {
            "fmp": FakeProvider("fmp", price=10.0, market_cap=None, include_history=False, revenue_growth=None),
            "yfinance": FakeProvider("yfinance", price=10.0, market_cap=1000, include_history=True, revenue_growth=0.1),
        }
        data = router.fetch_ticker("TEST")
        self.assertEqual("yfinance", data.provider_sources["market_cap"]["provider"])
        self.assertEqual("yfinance", data.provider_sources["price_history"]["provider"])


class FakeProvider:
    def __init__(self, name, price, market_cap, include_history, revenue_growth):
        self.provider_name = name
        self.primary_provider = name
        self.is_available = True
        self.price = price
        self.market_cap = market_cap
        self.include_history = include_history
        self.revenue_growth = revenue_growth

    def get_all_data(self, ticker, period="1y"):
        history = [{"date": f"2026-01-{(idx % 28) + 1:02d}", "close": self.price, "adjusted_close": self.price, "volume": 1000000} for idx in range(130)] if self.include_history else []
        data = TickerData(
            ticker=ticker,
            company_name="Test",
            latest_price=self.price,
            market_cap=self.market_cap,
            price_history=history,
            revenue_growth=self.revenue_growth,
            sector="Technology",
            industry="Software",
            primary_provider=self.provider_name,
        )
        for field in ["latest_price", "market_cap", "price_history", "revenue_growth"]:
            value = getattr(data, field)
            if value not in (None, [], {}):
                data.provider_sources[field] = ProviderField(value, self.provider_name, "2026-05-30T00:00:00Z").to_dict()
        data.field_sources = dict(data.provider_sources)
        return ProviderResult(True, self.provider_name, ticker, data=data)


if __name__ == "__main__":
    unittest.main()
