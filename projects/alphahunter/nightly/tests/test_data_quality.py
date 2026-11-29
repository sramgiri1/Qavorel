import unittest

from projects.alphahunter.nightly.providers.data_quality import evaluate_data_quality
from projects.alphahunter.nightly.providers.provider_registry import load_provider_config
from projects.alphahunter.nightly.providers.provider_types import TickerData


class DataQualityTests(unittest.TestCase):
    def test_data_quality_decreases_for_missing_fundamentals_fallback_and_conflicts(self):
        data = TickerData(ticker="TEST", latest_price=10, market_cap=1000000000, price_history=[{"close": 10}] * 130, sector="Technology", industry="Software")
        quality = evaluate_data_quality(data, load_provider_config(), provider_failures=["fmp"], fallback_used=True, conflicts=["price conflict"])
        self.assertLess(quality.quality_score, 1.0)
        self.assertIn("fundamentals", quality.missing_fields)
        self.assertTrue(quality.provider_conflicts)


if __name__ == "__main__":
    unittest.main()

