import sys
import unittest
from pathlib import Path


UNIVERSE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UNIVERSE_DIR))

from universe_filters import (
    has_sufficient_price_history,
    no_duplicate_share_class_conflict,
    passes_average_daily_dollar_volume,
    passes_market_cap_range,
    passes_min_share_price,
)
from universe_types import UniverseCandidate


class UniverseFilterTests(unittest.TestCase):
    def test_market_cap_filter_rejects_below_and_above_range(self):
        below = passes_market_cap_range(
            200000000,
            min_market_cap=300000000,
            max_market_cap=50000000000,
            allow_missing_market_cap=False,
        )
        above = passes_market_cap_range(
            60000000000,
            min_market_cap=300000000,
            max_market_cap=50000000000,
            allow_missing_market_cap=False,
        )
        self.assertFalse(below.passed)
        self.assertEqual("market_cap_below_min", below.reason_code)
        self.assertFalse(above.passed)
        self.assertEqual("market_cap_above_max", above.reason_code)

    def test_share_price_filter_rejects_low_prices(self):
        result = passes_min_share_price(2.5, 3.0)
        self.assertFalse(result.passed)
        self.assertEqual("share_price_below_min", result.reason_code)

    def test_dollar_volume_filter_rejects_low_volume(self):
        result = passes_average_daily_dollar_volume(
            1000000,
            min_average_daily_dollar_volume=5000000,
            allow_missing_volume=False,
        )
        self.assertFalse(result.passed)
        self.assertEqual("dollar_volume_below_min", result.reason_code)

    def test_price_history_filter_rejects_short_history(self):
        result = has_sufficient_price_history(20, 60)
        self.assertFalse(result.passed)
        self.assertEqual("insufficient_price_history", result.reason_code)

    def test_duplicate_share_class_filter_rejects_seen_company(self):
        candidate = UniverseCandidate(
            ticker="DUP",
            company={"id": "company_DUP"},
            security={"id": "security_DUP"},
            price_history=[],
            company_result_status="success",
            security_result_status="success",
            price_result_status="success",
        )
        result = no_duplicate_share_class_conflict(candidate, {"company_DUP"}, False)
        self.assertFalse(result.passed)
        self.assertEqual("duplicate_share_class", result.reason_code)


if __name__ == "__main__":
    unittest.main()
