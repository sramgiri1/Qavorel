import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import SCORING_DIR, bundle, context, remove_signal

sys.path.insert(0, str(SCORING_DIR))

from components.acceleration_score import calculate


class AccelerationScoreTests(unittest.TestCase):
    def test_acceleration_score_calculates_correctly(self):
        result = calculate(bundle(), context())
        self.assertEqual(20, result.raw_score)

    def test_acceleration_score_handles_insufficient_data(self):
        input_bundle = bundle()
        remove_signal(input_bundle, "revenue_growth_acceleration_3q")
        result = calculate(input_bundle, context())
        self.assertIn("revenue_growth_acceleration_3q", result.missing_inputs)
        self.assertLess(result.raw_score, 20)


if __name__ == "__main__":
    unittest.main()

