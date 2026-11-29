import unittest
from unittest.mock import patch

from projects.alphahunter.nightly.providers.finnhub_provider import FinnhubProvider


class FinnhubProviderMockedTests(unittest.TestCase):
    def test_finnhub_provider_normalizes_mocked_http_responses(self):
        provider = FinnhubProvider({"enabled": True, "api_key_env": "ALPHAHUNTER_FINNHUB_API_KEY"}, {})
        with patch.dict("os.environ", {"ALPHAHUNTER_FINNHUB_API_KEY": "test"}), patch.object(provider, "_get_json", side_effect=_mock_finnhub):
            result = provider.get_all_data("TEST")
        self.assertTrue(result.success)
        self.assertEqual("finnhub", result.data.provider_sources["latest_price"]["provider"])
        self.assertEqual(10.5, result.data.latest_price)


def _mock_finnhub(endpoint, params):
    if endpoint == "/stock/profile2":
        return {"name": "Test Systems Inc.", "finnhubIndustry": "Technology", "marketCapitalization": 1000, "shareOutstanding": 100}
    if endpoint == "/quote":
        return {"c": 10.5}
    if endpoint == "/stock/metric":
        return {"metric": {"revenueGrowthTTMYoy": 0.2, "grossMarginTTM": 50, "operatingMarginTTM": 20, "netProfitMarginTTM": 10, "roeTTM": 15}}
    return {}


if __name__ == "__main__":
    unittest.main()

