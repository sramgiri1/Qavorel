import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from support import SIGNALS_DIR

sys.path.insert(0, str(SIGNALS_DIR))

from signal_math import (
    linear_slope,
    percent_change,
    safe_divide,
    same_quarter_prior_year,
    simple_moving_average,
    trailing_twelve_months,
)
from support import bundle


class SignalMathTests(unittest.TestCase):
    def test_safe_divide_handles_zero_denominator(self):
        self.assertIsNone(safe_divide(10, 0))
        self.assertEqual(2, safe_divide(10, 5))

    def test_percent_change_handles_negative_and_zero_prior_values(self):
        self.assertEqual(0.5, percent_change(-3, -6))
        self.assertIsNone(percent_change(10, 0))

    def test_ttm_calculations_work(self):
        input_bundle = bundle()
        self.assertEqual(301000000.0, trailing_twelve_months(input_bundle.quarterly_fundamentals, "revenue"))

    def test_same_quarter_prior_year_lookup_works(self):
        input_bundle = bundle()
        latest = sorted(input_bundle.quarterly_fundamentals, key=lambda record: record["period_end"])[-1]
        prior = same_quarter_prior_year(input_bundle.quarterly_fundamentals, latest)
        self.assertEqual(2025, prior["fiscal_year"])
        self.assertEqual(1, prior["fiscal_quarter"])

    def test_moving_average_and_slope_work(self):
        self.assertEqual(5, simple_moving_average([2, 4, 6], 2))
        self.assertEqual(1.0, linear_slope([1, 2, 3]))


if __name__ == "__main__":
    unittest.main()
