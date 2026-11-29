import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import SCORING_DIR, bundle, context, remove_signal

sys.path.insert(0, str(SCORING_DIR))

from components.growth_score import calculate


class GrowthScoreTests(unittest.TestCase):
    def test_growth_score_calculates_correctly(self):
        result = calculate(bundle(), context())
        self.assertEqual(17, result.raw_score)
        self.assertEqual(20, result.max_score)

    def test_growth_score_handles_missing_secondary_signals(self):
        input_bundle = bundle()
        remove_signal(input_bundle, "net_income_growth_yoy")
        result = calculate(input_bundle, context())
        self.assertIn("net_income_growth_yoy", result.missing_inputs)
        self.assertLess(result.confidence, 1.0)

    def test_growth_score_treats_missing_revenue_growth_yoy_as_critical(self):
        input_bundle = bundle()
        remove_signal(input_bundle, "revenue_growth_yoy")
        result = calculate(input_bundle, context())
        self.assertIn("revenue_growth_yoy", result.missing_inputs)
        self.assertLessEqual(result.confidence, 0.9)


if __name__ == "__main__":
    unittest.main()

