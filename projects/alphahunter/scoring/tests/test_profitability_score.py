import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import SCORING_DIR, bundle, context, set_signal_value

sys.path.insert(0, str(SCORING_DIR))

from components.profitability_score import calculate


class ProfitabilityScoreTests(unittest.TestCase):
    def test_profitability_score_calculates_correctly(self):
        result = calculate(bundle(), context())
        self.assertEqual(8, result.raw_score)

    def test_profitability_score_handles_negative_margins(self):
        input_bundle = bundle()
        set_signal_value(input_bundle, "free_cash_flow_margin", -0.2)
        result = calculate(input_bundle, context())
        self.assertLess(result.raw_score, 8)


if __name__ == "__main__":
    unittest.main()

