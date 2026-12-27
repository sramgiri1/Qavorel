import unittest
from unittest.mock import patch

from projects.alphahunter.nightly.providers.fmp_provider import FMPProvider


class FMPProviderMockedTests(unittest.TestCase):
    def test_fmp_provider_normalizes_mocked_http_responses(self):
        provider = FMPProvider({"enabled": True, "api_key_env": "ALPHAHUNTER_FMP_API_KEY"}, {})
        with patch.dict("os.environ", {"ALPHAHUNTER_FMP_API_KEY": "test", "QAVOREL_FMP_API_KEY": "test"}), patch.object(provider, "_get_json", side_effect=_mock_fmp):
            result = provider.get_all_data("TEST")
        self.assertTrue(result.success)
        self.assertEqual("fmp", result.data.provider_sources["market_cap"]["provider"])
        self.assertEqual(1000000000, result.data.market_cap)


def _mock_fmp(endpoint, params=None, **_kwargs):
    if endpoint == "profile":
        return [{"companyName": "Test Systems Inc.", "sector": "Technology", "industry": "Data Infrastructure", "mktCap": 1000000000, "description": "Cloud infrastructure"}]
    if endpoint == "quote":
        return [{"price": 10.5, "avgVolume": 1000000}]
    if endpoint == "income_statement":
        return [{"revenue": 120}, {}, {}, {}, {"revenue": 100}]
    if endpoint == "cash_flow_statement":
        return [{"freeCashFlow": 25}]
    if endpoint == "balance_sheet_statement":
        return [{"totalDebt": 10, "cashAndCashEquivalents": 20}]
    if endpoint == "ratios":
        return [{"grossProfitMargin": 0.5, "operatingProfitMargin": 0.2, "netProfitMargin": 0.1, "debtEquityRatio": 0.4, "returnOnEquity": 0.15}]
    return []


if __name__ == "__main__":
    unittest.main()
