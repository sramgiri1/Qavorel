import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import SCORING_DIR, bundle, context, remove_signal

sys.path.insert(0, str(SCORING_DIR))

from components.valuation_reasonableness_score import calculate


class ValuationReasonablenessScoreTests(unittest.TestCase):
    def test_valuation_reasonableness_score_calculates_correctly(self):
        result = calculate(bundle(), context())
        self.assertEqual(7, result.raw_score)

    def test_valuation_reasonableness_score_handles_missing_signals(self):
        input_bundle = bundle()
        remove_signal(input_bundle, "revenue_growth_adjusted_price_to_sales")
        result = calculate(input_bundle, context())
        self.assertIn("revenue_growth_adjusted_price_to_sales", result.missing_inputs)
        self.assertLess(result.confidence, 1.0)


if __name__ == "__main__":
    unittest.main()

