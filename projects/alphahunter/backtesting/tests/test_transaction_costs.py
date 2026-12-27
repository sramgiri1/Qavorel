import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from transaction_costs import calculate_transaction_cost


class TransactionCostsTests(unittest.TestCase):
    def test_transaction_cost_calculation_works(self):
        cost = calculate_transaction_cost(10000, {"commission_per_trade": 1, "commission_bps": 5, "slippage_bps": 10, "market_impact_bps": 2})
        self.assertAlmostEqual(8.0, cost.total_cost)
        self.assertAlmostEqual(10.0, cost.slippage)


if __name__ == "__main__":
    unittest.main()
