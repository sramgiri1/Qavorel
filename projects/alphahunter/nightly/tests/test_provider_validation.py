import unittest

from projects.alphahunter.nightly.providers.provider_validation import validate_provider_run


class ProviderValidationTests(unittest.TestCase):
    def test_provider_validation_passes_with_fmp_coverage(self):
        summary = {
            "tickers_requested": 2,
            "tickers_successful": 2,
            "tickers_failed": 0,
            "providers_available": ["fmp", "yfinance"],
            "fallback_counts": {},
            "cache_hit_count": 1,
            "cache_miss_count": 1,
            "low_quality_count": 0,
        }
        field_sources = [
            {"ticker": "A", "provider": "fmp", "field": "company_name"},
            {"ticker": "A", "provider": "fmp", "field": "market_cap"},
            {"ticker": "A", "provider": "fmp", "field": "revenue_growth"},
            {"ticker": "A", "provider": "fmp", "field": "free_cash_flow"},
            {"ticker": "A", "provider": "fmp", "field": "debt_to_equity"},
        ]
        result = validate_provider_run(summary, field_sources, [], [], fmp_key_status="present")
        self.assertEqual("passed", result["validation_status"])
        self.assertTrue(result["fmp_provider_available"])

    def test_provider_validation_warns_on_conflicts(self):
        summary = {"tickers_requested": 1, "tickers_successful": 1, "providers_available": ["fmp"], "fallback_counts": {}}
        result = validate_provider_run(summary, [], [], [{"field_name": "market_cap"}], fmp_key_status="present")
        self.assertEqual("passed_with_warnings", result["validation_status"])


if __name__ == "__main__":
    unittest.main()
