import tempfile
import unittest
from pathlib import Path

from projects.alphahunter.nightly.backtest.backtest_config import load_backtest_config
from projects.alphahunter.nightly.backtest.backtest_integration import run_lightweight_backtest
from projects.alphahunter.nightly.tests.backtest_test_helpers import write_backtest_fixture


class BacktestReportTests(unittest.TestCase):
    def test_backtest_report_outputs_are_written(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = write_backtest_fixture(Path(tempdir))
            result = run_lightweight_backtest(config_path)
            paths = result["output_paths"]
            self.assertTrue(Path(paths["latest_backtest_json"]).exists())
            self.assertTrue(Path(paths["latest_backtest_md"]).exists())
            self.assertTrue(Path(paths["latest_backtest_summary_json"]).exists())
            self.assertTrue(Path(paths["strategy_results_json"]).exists())
            self.assertTrue(Path(paths["filter_comparison_json"]).exists())
            self.assertIn("Lightweight Backtest Snapshot", (Path(tempdir) / "latest_report.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
