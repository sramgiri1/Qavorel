import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from projects.alphahunter.nightly import run
from projects.alphahunter.nightly.config import load_config
from projects.alphahunter.nightly.outcomes.outcome_config import load_outcome_config
from projects.alphahunter.nightly.outcomes.outcome_integration import run_outcome_tracking
from projects.alphahunter.nightly.outcomes.price_tracker import PriceTracker
from projects.alphahunter.nightly.tests.outcome_test_helpers import fake_scanner_result, price_rows, sample_candidate, write_outcome_fixture


class OutcomeIntegrationTests(unittest.TestCase):
    def test_outcome_tracking_writes_outputs_and_updates_report(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = write_outcome_fixture(Path(tempdir))
            result = run_outcome_tracking(config_path, price_tracker=PriceTracker(price_data={"TEST": price_rows()}))
            paths = result["output_paths"]
            self.assertTrue(Path(paths["latest_outcome_report_md"]).exists())
            self.assertTrue(Path(paths["latest_outcome_summary_json"]).exists())
            self.assertTrue(Path(paths["cohort_summary"]).exists())
            self.assertIn("Historical Outcome Tracking", (Path(tempdir) / "latest_report.md").read_text(encoding="utf-8"))

    def test_runner_works_with_outcomes_enabled_disabled_and_failure(self):
        with tempfile.TemporaryDirectory() as tempdir:
            temp = Path(tempdir)
            config_path = write_outcome_fixture(temp)
            nightly_config = load_config()
            nightly_config["outcome_config_file"] = str(config_path)
            nightly_config["use_calibration"] = False
            nightly_config["use_news_catalyst_lite"] = False
            nightly_config["use_watchlist_triage"] = False
            nightly_config["use_smart_alerts"] = False
            nightly_config["use_lightweight_backtest"] = False
            nightly_config_path = temp / "nightly.json"
            nightly_config_path.write_text(json.dumps(nightly_config), encoding="utf-8")
            fake = fake_scanner_result(temp)
            with patch.object(run, "NightlyScanner", return_value=FakeScanner(fake)), patch.object(run, "run_outcome_tracking", return_value={"summary": {}, "output_paths": {}}):
                self.assertEqual(0, run.main([str(nightly_config_path)]))
            with patch.object(run, "NightlyScanner", return_value=FakeScanner(fake)), patch.object(run, "run_outcome_tracking") as outcome:
                self.assertEqual(0, run.main([str(nightly_config_path), "--disable-outcomes"]))
                outcome.assert_not_called()
            with patch.object(run, "NightlyScanner", return_value=FakeScanner(fake)), patch.object(run, "run_outcome_tracking", side_effect=RuntimeError("mock outcome failure")), patch.object(run, "write_outcome_error", return_value=temp / "outcome_error.json"):
                self.assertEqual(0, run.main([str(nightly_config_path)]))


class FakeScanner:
    def __init__(self, result):
        self.result = result

    def run(self):
        return self.result


if __name__ == "__main__":
    unittest.main()
