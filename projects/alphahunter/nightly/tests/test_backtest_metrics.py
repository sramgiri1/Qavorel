import unittest

from projects.alphahunter.nightly.backtest.metrics import summarize_window


class BacktestMetricsTests(unittest.TestCase):
    def test_metrics_calculate_return_hit_rate_and_excess(self):
        returns = [
            {"ticker": "AAA", "window_name": "one_week", "status": "complete", "forward_return": 0.1, "benchmark_return": 0.02, "excess_return": 0.08},
            {"ticker": "BBB", "window_name": "one_week", "status": "complete", "forward_return": -0.05, "benchmark_return": 0.02, "excess_return": -0.07},
        ]
        result = summarize_window("one_week", 5, returns, [], minimum_completed=1)
        self.assertAlmostEqual(0.025, result["average_return"])
        self.assertAlmostEqual(0.5, result["hit_rate"])
        self.assertAlmostEqual(0.005, result["average_excess_return"])


if __name__ == "__main__":
    unittest.main()
