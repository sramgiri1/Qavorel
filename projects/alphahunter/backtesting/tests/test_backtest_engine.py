import tempfile
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import BACKTESTING_DIR, GENERATED_AT, make_temp_config

sys.path.insert(0, str(BACKTESTING_DIR))
from backtest_engine import run_backtest


class BacktestEngineTests(unittest.TestCase):
    def test_backtest_engine_runs_with_fixture_data(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = make_temp_config(tempdir)
            result = run_backtest(config_path=config_path, output_dir=Path(tempdir) / "backtests", generated_at=GENERATED_AT)
        self.assertEqual("passed", result.validation_status)
        self.assertEqual(7, len(result.strategies))

    def test_backtest_engine_writes_required_output_files(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = make_temp_config(tempdir)
            result = run_backtest(config_path=config_path, output_dir=Path(tempdir) / "backtests", generated_at=GENERATED_AT)
            for key in ["result", "summary", "report", "equity_curves", "trades", "holdings_by_rebalance"]:
                self.assertTrue(Path(result.output_paths[key]).exists())


if __name__ == "__main__":
    unittest.main()
