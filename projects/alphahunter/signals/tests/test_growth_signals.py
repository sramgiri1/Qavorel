import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from support import SIGNALS_DIR, bundle, cloned_bundle, context

sys.path.insert(0, str(SIGNALS_DIR))

from calculators.growth_signals import revenue_growth_yoy


class GrowthSignalTests(unittest.TestCase):
    def test_growth_signal_calculates_correctly(self):
        result = revenue_growth_yoy(bundle(), context()).to_dict()
        self.assertFalse(result["error_state"]["has_error"])
        self.assertAlmostEqual(0.3225806451612903, result["value"]["normalized_value"])
        self.assertGreater(len(result["source_inputs"]), 0)

    def test_growth_signal_returns_structured_error_for_missing_data(self):
        input_bundle = cloned_bundle()
        input_bundle.quarterly_fundamentals = []
        result = revenue_growth_yoy(input_bundle, context()).to_dict()
        self.assertTrue(result["error_state"]["has_error"])
        self.assertIn("quarterly_fundamentals", result["data_quality"]["missing_fields"])


if __name__ == "__main__":
    unittest.main()

