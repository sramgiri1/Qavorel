import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import SCORING_DIR, bundle, context, set_signal_value

sys.path.insert(0, str(SCORING_DIR))

from components.risk_penalty import PENALTIES, calculate


class RiskPenaltyTests(unittest.TestCase):
    def test_risk_penalty_applies_correct_penalties(self):
        input_bundle = bundle()
        set_signal_value(input_bundle, "negative_free_cash_flow_flag", True)
        result = calculate(input_bundle, context())
        self.assertEqual(-3, result.raw_score)

    def test_risk_penalty_clamps_at_minus_25(self):
        input_bundle = bundle()
        for signal_name in PENALTIES:
            set_signal_value(input_bundle, signal_name, True)
        result = calculate(input_bundle, context())
        self.assertEqual(-25, result.raw_score)


if __name__ == "__main__":
    unittest.main()

