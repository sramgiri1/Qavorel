import unittest

from projects.alphahunter.nightly.backtest.backtest_config import load_backtest_config
from projects.alphahunter.nightly.backtest.bias_checks import run_bias_checks


class LightweightBiasChecksTests(unittest.TestCase):
    def test_bias_checks_emit_limited_sample_and_pending_warnings(self):
        config = load_backtest_config()
        results = [{"completed_candidate_count": 0, "windows": {"one_week": {"pending_candidate_count": 2}}}]
        warnings = run_bias_checks([{"ticker": "AAA", "selection_date": "2026-05-30", "selection_price": None}], results, config, False)
        self.assertIn("low_sample_size", warnings)
        self.assertIn("pending_windows", warnings)
        self.assertIn("benchmark_missing", warnings)
        self.assertIn("missing_selection_price", warnings)


if __name__ == "__main__":
    unittest.main()
