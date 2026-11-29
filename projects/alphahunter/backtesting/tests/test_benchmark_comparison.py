import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import BACKTESTING_DIR, benchmark_prices

sys.path.insert(0, str(BACKTESTING_DIR))
from benchmark_comparison import beta_vs_benchmark, compare_to_benchmark


class BenchmarkComparisonTests(unittest.TestCase):
    def test_benchmark_total_return_and_alpha_work(self):
        curve = [{"date": "2023-01-31", "value": 100000}, {"date": "2023-06-30", "value": 112000}]
        result = compare_to_benchmark(curve, benchmark_prices(), 100000, "MOCK_SPY")
        self.assertGreater(result["total_return"], 0)
        self.assertAlmostEqual(0.06, result["alpha_vs_benchmark"])

    def test_beta_vs_benchmark_calculation_works(self):
        self.assertIsNotNone(beta_vs_benchmark([0.01, 0.02, -0.01], [0.005, 0.015, -0.005]))


if __name__ == "__main__":
    unittest.main()
