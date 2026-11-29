import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rebalance_rules import generate_rebalance_dates


class RebalanceRulesTests(unittest.TestCase):
    def test_monthly_rebalance_dates_generate_correctly(self):
        calendar = ["2023-01-31", "2023-02-28", "2023-03-31", "2023-04-28"]
        self.assertEqual(calendar, generate_rebalance_dates("2023-01-01", "2023-04-30", "monthly", calendar))

    def test_quarterly_rebalance_dates_generate_correctly(self):
        calendar = ["2023-01-31", "2023-02-28", "2023-03-31", "2023-04-28", "2023-06-30"]
        self.assertEqual(["2023-03-31", "2023-06-30"], generate_rebalance_dates("2023-01-01", "2023-06-30", "quarterly", calendar))


if __name__ == "__main__":
    unittest.main()
