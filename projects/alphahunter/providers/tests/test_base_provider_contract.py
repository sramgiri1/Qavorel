import inspect
import sys
import unittest
from pathlib import Path


PROVIDERS_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROVIDERS_DIR))

from adapters.mock_provider import MockProvider
from base_provider import AlphaHunterProvider
from provider_types import ProviderResult


REQUIRED_METHODS = [
    "get_company_profile",
    "get_security",
    "get_price_history",
    "get_quarterly_fundamentals",
    "get_annual_fundamentals",
    "get_earnings_events",
    "get_earnings_transcripts",
    "get_news",
    "get_analyst_events",
    "get_institutional_holdings",
    "get_insider_transactions",
]


class BaseProviderContractTests(unittest.TestCase):
    def test_base_provider_is_abstract(self):
        self.assertTrue(inspect.isabstract(AlphaHunterProvider))

    def test_base_provider_exposes_required_methods(self):
        for method in REQUIRED_METHODS:
            with self.subTest(method=method):
                self.assertTrue(hasattr(AlphaHunterProvider, method))

    def test_mock_provider_implements_required_methods(self):
        provider = MockProvider()
        for method in REQUIRED_METHODS:
            with self.subTest(method=method):
                self.assertTrue(callable(getattr(provider, method)))

    def test_provider_methods_return_provider_result(self):
        provider = MockProvider()
        result = provider.get_company_profile("TEST")
        self.assertIsInstance(result, ProviderResult)
        self.assertIsInstance(result.errors, list)
        self.assertIsInstance(result.warnings, list)


if __name__ == "__main__":
    unittest.main()
