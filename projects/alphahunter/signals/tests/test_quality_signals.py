import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from support import SIGNALS_DIR, bundle, cloned_bundle, context, metric_set

sys.path.insert(0, str(SIGNALS_DIR))

from calculators.quality_signals import debt_to_equity, gross_margin


class QualitySignalTests(unittest.TestCase):
    def test_margin_calculates_correctly(self):
        result = gross_margin(bundle(), context()).to_dict()
        self.assertFalse(result["error_state"]["has_error"])
        self.assertEqual(0.65, result["value"]["normalized_value"])

    def test_quality_signal_handles_zero_revenue(self):
        input_bundle = cloned_bundle()
        latest = sorted(input_bundle.quarterly_fundamentals, key=lambda record: record["period_end"])[-1]
        metric_set(latest, "revenue", 0)
        result = gross_margin(input_bundle, context()).to_dict()
        self.assertTrue(result["error_state"]["has_error"])

    def test_quality_signal_handles_negative_equity(self):
        input_bundle = cloned_bundle()
        latest = sorted(input_bundle.quarterly_fundamentals, key=lambda record: record["period_end"])[-1]
        metric_set(latest, "shareholders_equity", -1000000)
        result = debt_to_equity(input_bundle, context()).to_dict()
        self.assertFalse(result["error_state"]["has_error"])
        self.assertLess(result["value"]["normalized_value"], 0)


if __name__ == "__main__":
    unittest.main()

