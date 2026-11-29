import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from projects.alphahunter.nightly import run
from projects.alphahunter.nightly.config import load_config
from projects.alphahunter.nightly.tests.outcome_test_helpers import fake_scanner_result
from projects.alphahunter.nightly.tests.triage_test_helpers import write_triage_fixture
from projects.alphahunter.nightly.triage.triage_integration import run_triage


class TriageIntegrationTests(unittest.TestCase):
    def test_triage_integration_writes_outputs_and_updates_report(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = write_triage_fixture(Path(tempdir))
            result = run_triage(config_path)
            self.assertTrue(Path(result["output_paths"]["latest_triage_summary_json"]).exists())
            self.assertIn("Watchlist Triage", (Path(tempdir) / "latest_report.md").read_text(encoding="utf-8"))

    def test_runner_works_with_triage_enabled_disabled_and_failure(self):
        with tempfile.TemporaryDirectory() as tempdir:
            temp = Path(tempdir)
            triage_config_path = write_triage_fixture(temp)
            nightly_config = load_config()
            nightly_config["use_calibration"] = False
            nightly_config["use_outcome_tracking"] = False
            nightly_config["use_news_catalyst_lite"] = False
            nightly_config["use_smart_alerts"] = False
            nightly_config["use_lightweight_backtest"] = False
            nightly_config["triage_config_file"] = str(triage_config_path)
            nightly_config_path = temp / "nightly.json"
            nightly_config_path.write_text(json.dumps(nightly_config), encoding="utf-8")
            fake = fake_scanner_result(temp)
            with patch.object(run, "NightlyScanner", return_value=FakeScanner(fake)), patch.object(run, "run_triage", return_value={"summary": {"review_queue_count": 0, "bucket_counts": {}}, "output_paths": {}}):
                self.assertEqual(0, run.main([str(nightly_config_path)]))
            with patch.object(run, "NightlyScanner", return_value=FakeScanner(fake)), patch.object(run, "run_triage") as triage:
                self.assertEqual(0, run.main([str(nightly_config_path), "--disable-triage"]))
                triage.assert_not_called()
            with patch.object(run, "NightlyScanner", return_value=FakeScanner(fake)), patch.object(run, "run_triage", side_effect=RuntimeError("mock triage failure")), patch.object(run, "write_triage_error", return_value=temp / "triage_error.json"):
                self.assertEqual(0, run.main([str(nightly_config_path)]))


class FakeScanner:
    def __init__(self, result):
        self.result = result

    def run(self):
        return self.result


if __name__ == "__main__":
    unittest.main()
