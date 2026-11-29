import json
import tempfile
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import BACKTESTING_DIR, GENERATED_AT, make_temp_config

sys.path.insert(0, str(BACKTESTING_DIR))
from backtest_engine import run_backtest
from result_validator import contains_recommendation_language


class NoRecommendationLanguageTests(unittest.TestCase):
    def test_no_recommendation_language_appears(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = make_temp_config(tempdir)
            result = run_backtest(config_path=config_path, output_dir=Path(tempdir) / "backtests", generated_at=GENERATED_AT)
            text = json.dumps(result.to_dict()) + Path(result.output_paths["report"]).read_text(encoding="utf-8")
        self.assertFalse(contains_recommendation_language(text))

    def test_no_agents_or_dashboard_are_added(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = make_temp_config(tempdir)
            result = run_backtest(config_path=config_path, output_dir=Path(tempdir) / "backtests", generated_at=GENERATED_AT)
        text = json.dumps(result.to_dict()).lower()
        self.assertNotIn("agent workflow", text)
        self.assertNotIn("dashboard", text)


if __name__ == "__main__":
    unittest.main()
