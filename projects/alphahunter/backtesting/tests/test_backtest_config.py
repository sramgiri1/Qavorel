import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import BACKTESTING_DIR, config, fixture, strategy_definitions


class BacktestConfigTests(unittest.TestCase):
    def test_backtest_config_loads_successfully(self):
        cfg = config()
        self.assertEqual("alpha_score_v1_mock_backtest", cfg["backtest_name"])
        self.assertEqual("fixture", cfg["mode"])
        self.assertIn("top_alpha_score", cfg["strategies"])

    def test_strategy_definitions_and_fixtures_load_successfully(self):
        definitions = strategy_definitions()
        self.assertIn("component_leader", definitions)
        self.assertTrue(fixture("mock_historical_score_snapshots.json"))


if __name__ == "__main__":
    unittest.main()
