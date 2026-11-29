import sys
import unittest
from pathlib import Path


PROVIDERS_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROVIDERS_DIR))

from adapters.mock_provider import MockProvider
from provider_types import ProviderStatus


class MockProviderTests(unittest.TestCase):
    def setUp(self):
        self.provider = MockProvider()

    def test_mock_provider_returns_company_for_test_symbol(self):
        result = self.provider.get_company_profile("TEST")
        self.assertTrue(result.success)
        self.assertEqual(ProviderStatus.SUCCESS, result.status)
        self.assertEqual("TEST", result.data["ticker"])
        self.assertEqual("mock", result.provider_name)

    def test_mock_provider_returns_all_supported_data_for_test_symbol(self):
        results = [
            self.provider.get_company_profile("TEST"),
            self.provider.get_security("TEST"),
            self.provider.get_price_history("TEST", "2026-05-28", "2026-05-29"),
            self.provider.get_quarterly_fundamentals("TEST"),
            self.provider.get_annual_fundamentals("TEST"),
            self.provider.get_earnings_events("TEST"),
            self.provider.get_earnings_transcripts("TEST"),
            self.provider.get_news("TEST", "2026-05-01", "2026-05-30"),
            self.provider.get_analyst_events("TEST"),
            self.provider.get_institutional_holdings("TEST"),
            self.provider.get_insider_transactions("TEST"),
        ]
        for result in results:
            with self.subTest(capability=result.request.capability.value):
                self.assertTrue(result.success)
                self.assertEqual(ProviderStatus.SUCCESS, result.status)
                self.assertGreater(result.normalized_record_count, 0)

    def test_unknown_ticker_returns_structured_no_data(self):
        result = self.provider.get_company_profile("UNKNOWN")
        self.assertFalse(result.success)
        self.assertEqual(ProviderStatus.NO_DATA, result.status)
        self.assertIsNone(result.data)
        self.assertGreater(len(result.errors), 0)

    def test_unknown_ticker_list_method_returns_empty_list(self):
        result = self.provider.get_price_history("UNKNOWN", "2026-05-01", "2026-05-30")
        self.assertFalse(result.success)
        self.assertEqual(ProviderStatus.NO_DATA, result.status)
        self.assertEqual([], result.data)
        self.assertGreater(len(result.errors), 0)


if __name__ == "__main__":
    unittest.main()
