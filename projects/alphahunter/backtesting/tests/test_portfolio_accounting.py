import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from portfolio_accounting import calculate_cash_after_trades, calculate_target_shares, update_positions


class PortfolioAccountingTests(unittest.TestCase):
    def test_target_shares_and_cash_update_work(self):
        self.assertEqual(5, calculate_target_shares(100, 20))
        cash = calculate_cash_after_trades(1000, [{"quantity": 5, "price": 20, "cost": 1}])
        self.assertEqual(899, cash)

    def test_update_positions_works(self):
        positions = update_positions({}, [{"ticker": "TEST", "quantity": 5, "price": 20}])
        self.assertEqual(5, positions["TEST"]["shares"])


if __name__ == "__main__":
    unittest.main()
