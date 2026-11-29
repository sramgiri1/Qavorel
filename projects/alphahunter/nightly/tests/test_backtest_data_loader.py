import tempfile
import unittest
from pathlib import Path

from projects.alphahunter.nightly.backtest.backtest_config import load_backtest_config
from projects.alphahunter.nightly.backtest.backtest_data_loader import load_backtest_candidates
from projects.alphahunter.nightly.tests.backtest_test_helpers import candidate, write_backtest_fixture


class BacktestDataLoaderTests(unittest.TestCase):
    def test_data_loader_loads_outcomes_and_deduplicates(self):
        with tempfile.TemporaryDirectory() as tempdir:
            records = [candidate("AAA", 1, 90), candidate("AAA", 1, 90)]
            config_path = write_backtest_fixture(Path(tempdir), records)
            config = load_backtest_config(config_path)
            candidates, warnings = load_backtest_candidates(config)
            self.assertEqual(1, len(candidates))
            self.assertEqual("AAA", candidates[0]["ticker"])
            self.assertFalse(any("no_backtest" in warning for warning in warnings))


if __name__ == "__main__":
    unittest.main()
