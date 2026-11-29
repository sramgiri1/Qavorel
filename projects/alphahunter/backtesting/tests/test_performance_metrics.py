import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from performance_metrics import cagr, sharpe_ratio, total_return, turnover, volatility, win_rate


class PerformanceMetricsTests(unittest.TestCase):
    def test_return_cagr_volatility_and_sharpe_work(self):
        self.assertAlmostEqual(0.1, total_return(100, 110))
        self.assertGreater(cagr(100, 121, "2023-01-01", "2025-01-01"), 0)
        returns = [0.01, -0.005, 0.02]
        self.assertGreater(volatility(returns), 0)
        self.assertIsNotNone(sharpe_ratio(returns))

    def test_win_rate_and_turnover_work(self):
        self.assertAlmostEqual(2 / 3, win_rate([0.01, -0.01, 0.02]))
        self.assertAlmostEqual(0.3, turnover([{"notional": 100}, {"notional": -200}], 1000))


if __name__ == "__main__":
    unittest.main()
