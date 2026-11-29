import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from support import SIGNALS_DIR, bundle, cloned_bundle, context, metric_set

sys.path.insert(0, str(SIGNALS_DIR))

from calculators.valuation_signals import market_cap, price_to_sales_ttm


class ValuationSignalTests(unittest.TestCase):
    def test_price_to_sales_ttm_calculates_correctly(self):
        result = price_to_sales_ttm(bundle(), context()).to_dict()
        self.assertFalse(result["error_state"]["has_error"])
        self.assertAlmostEqual(4.983388704318937, result["value"]["normalized_value"])

    def test_market_cap_can_be_derived_when_reported_market_cap_missing(self):
        input_bundle = cloned_bundle()
        metric_set(input_bundle.security, "market_cap", None)
        result = market_cap(input_bundle, context()).to_dict()
        self.assertFalse(result["error_state"]["has_error"])
        self.assertEqual(1500000000.0, result["value"]["normalized_value"])
        self.assertTrue(any("calculated" in note for note in result["notes"]))

    def test_valuation_signal_handles_missing_market_cap(self):
        input_bundle = cloned_bundle()
        metric_set(input_bundle.security, "market_cap", None)
        metric_set(input_bundle.security, "shares_outstanding", None)
        input_bundle.daily_prices = []
        result = price_to_sales_ttm(input_bundle, context()).to_dict()
        self.assertTrue(result["error_state"]["has_error"])
        self.assertIn("market_cap", result["data_quality"]["missing_fields"])


if __name__ == "__main__":
    unittest.main()

