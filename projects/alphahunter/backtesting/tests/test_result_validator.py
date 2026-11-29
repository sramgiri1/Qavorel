import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from result_validator import contains_recommendation_language, validate_backtest_result


class ResultValidatorTests(unittest.TestCase):
    def test_result_validator_catches_invalid_results(self):
        result = {
            "start_date": "2024-01-01",
            "end_date": "2023-01-01",
            "initial_capital": -1,
            "strategies": [{"strategy_name": "bad", "equity_curve": [], "trades": [], "final_value": 0}],
            "benchmark": {},
        }
        validation = validate_backtest_result(result)
        self.assertFalse(validation.passed)
        self.assertTrue(validation.errors)

    def test_recommendation_language_detector_works(self):
        self.assertTrue(contains_recommendation_language("This is guaranteed."))
        self.assertFalse(contains_recommendation_language("This is hypothetical research output."))


if __name__ == "__main__":
    unittest.main()
