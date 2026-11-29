import tempfile
import unittest
from pathlib import Path

from projects.alphahunter.nightly.backtest.backtest_config import load_backtest_config
from projects.alphahunter.nightly.backtest.backtest_data_loader import load_backtest_candidates
from projects.alphahunter.nightly.backtest.strategy_runner import run_strategies
from projects.alphahunter.nightly.tests.backtest_test_helpers import write_backtest_fixture


class StrategyRunnerTests(unittest.TestCase):
    def test_strategy_runner_groups_candidates_and_evaluates_outcomes(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = write_backtest_fixture(Path(tempdir))
            config = load_backtest_config(config_path)
            candidates, _ = load_backtest_candidates(config)
            results = run_strategies(candidates, config)
            by_name = {result["strategy_name"]: result for result in results}
            self.assertIn("top_10_brain_v2", by_name)
            self.assertEqual(1, by_name["top_10_brain_v2"]["cohort_count"])
            self.assertGreater(by_name["top_10_brain_v2"]["selected_candidate_count"], 0)
            self.assertGreater(by_name["top_10_brain_v2"]["completed_candidate_count"], 0)
            self.assertNotIn("current_return", by_name["top_10_brain_v2"]["selections"][0]["candidate"])


if __name__ == "__main__":
    unittest.main()
