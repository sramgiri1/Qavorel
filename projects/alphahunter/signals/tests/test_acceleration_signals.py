import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from support import SIGNALS_DIR, bundle, context

sys.path.insert(0, str(SIGNALS_DIR))

from calculators.acceleration_signals import (
    _trend_direction,
    revenue_growth_acceleration_3q,
    revenue_growth_acceleration_consistency,
)


class AccelerationSignalTests(unittest.TestCase):
    def test_acceleration_signal_calculates_correctly(self):
        result = revenue_growth_acceleration_3q(bundle(), context()).to_dict()
        self.assertFalse(result["error_state"]["has_error"])
        self.assertGreater(result["value"]["normalized_value"], 0)
        self.assertTrue(any("quarterly_yoy_growth_values=" in note for note in result["notes"]))

    def test_acceleration_consistency_detects_accelerating_flat_and_decelerating_cases(self):
        consistency = revenue_growth_acceleration_consistency(bundle(), context()).to_dict()
        self.assertTrue(consistency["value"]["normalized_value"])
        self.assertEqual("flat", _trend_direction([0.1, 0.1, 0.1]))
        self.assertEqual("decelerating", _trend_direction([0.3, 0.2, 0.1]))


if __name__ == "__main__":
    unittest.main()

