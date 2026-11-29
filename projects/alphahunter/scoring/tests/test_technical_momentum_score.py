import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import SCORING_DIR, bundle, context, remove_signal

sys.path.insert(0, str(SCORING_DIR))

from components.technical_momentum_score import calculate


class TechnicalMomentumScoreTests(unittest.TestCase):
    def test_technical_momentum_score_calculates_correctly(self):
        result = calculate(bundle(), context())
        self.assertEqual(5, result.raw_score)

    def test_technical_momentum_score_handles_missing_price_history(self):
        input_bundle = bundle()
        remove_signal(input_bundle, "distance_from_52_week_high")
        result = calculate(input_bundle, context())
        self.assertIn("distance_from_52_week_high", result.missing_inputs)


if __name__ == "__main__":
    unittest.main()

