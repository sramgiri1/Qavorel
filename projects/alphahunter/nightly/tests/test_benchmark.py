import unittest

from projects.alphahunter.nightly.backtest.benchmark import BenchmarkProvider


class BenchmarkTests(unittest.TestCase):
    def test_benchmark_comparison_works_with_mocked_data(self):
        provider = BenchmarkProvider("SPY", {"SPY": [{"date": "2026-05-30", "adjusted_close": 100}, {"date": "2026-06-01", "adjusted_close": 101}, {"date": "2026-06-02", "adjusted_close": 102}]})
        result = provider.window_return("2026-05-30", "two_day", 2)
        self.assertEqual("complete", result.status)
        self.assertAlmostEqual(0.02, result.benchmark_return)

    def test_benchmark_missing_is_unavailable(self):
        result = BenchmarkProvider("SPY", {}).window_return("2026-05-30", "one_week", 5)
        self.assertEqual("unavailable", result.status)


if __name__ == "__main__":
    unittest.main()
