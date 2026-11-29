import unittest

from projects.alphahunter.nightly.providers.provider_router import ProviderRouter
from projects.alphahunter.nightly.tests.test_provider_router import FakeProvider


class ProviderFallbackTests(unittest.TestCase):
    def test_provider_router_falls_back_from_fmp_to_finnhub_to_yfinance(self):
        router = ProviderRouter(no_cache=True)
        router.provider_config["primary_provider"] = "fmp"
        router.provider_config["fallback_providers"] = ["finnhub", "yfinance"]
        router.registry.providers = {
            "fmp": FakeProvider("fmp", success=False),
            "finnhub": FakeProvider("finnhub", success=False),
            "yfinance": FakeProvider("yfinance", success=True, include_history=True),
        }
        data = router.fetch_ticker("TEST")
        self.assertEqual("yfinance", data.provider_sources["latest_price"]["provider"])
        self.assertEqual(2, len(router.failures))
        self.assertEqual(1, router.summary().fallback_counts.get("yfinance", 0))


if __name__ == "__main__":
    unittest.main()
