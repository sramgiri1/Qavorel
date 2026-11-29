import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from projects.alphahunter.nightly import run
from projects.alphahunter.nightly.alerts.alert_integration import run_alerts
from projects.alphahunter.nightly.config import load_config
from projects.alphahunter.nightly.tests.alert_test_helpers import write_alert_fixture
from projects.alphahunter.nightly.tests.outcome_test_helpers import fake_scanner_result


class AlertIntegrationTests(unittest.TestCase):
    def test_alert_integration_writes_outputs_and_updates_report(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = write_alert_fixture(Path(tempdir))
            result = run_alerts(config_path)
            self.assertTrue(Path(result["output_paths"]["latest_alert_summary_json"]).exists())
            self.assertIn("Smart Alerts", (Path(tempdir) / "latest_report.md").read_text(encoding="utf-8"))

    def test_runner_works_with_alerts_enabled_disabled_and_failure(self):
        with tempfile.TemporaryDirectory() as tempdir:
            temp = Path(tempdir)
            alert_config_path = write_alert_fixture(temp)
            nightly_config = load_config()
            nightly_config["use_calibration"] = False
            nightly_config["use_outcome_tracking"] = False
            nightly_config["use_watchlist_triage"] = False
            nightly_config["use_news_catalyst_lite"] = False
            nightly_config["use_lightweight_backtest"] = False
            nightly_config["alert_config_file"] = str(alert_config_path)
            nightly_config_path = temp / "nightly.json"
            nightly_config_path.write_text(json.dumps(nightly_config), encoding="utf-8")
            fake = fake_scanner_result(temp)
            with patch.object(run, "NightlyScanner", return_value=FakeScanner(fake)), patch.object(run, "run_alerts", return_value={"summary": {"unsuppressed_alerts": 0, "suppressed_alerts": 0}, "output_paths": {}}):
                self.assertEqual(0, run.main([str(nightly_config_path)]))
            with patch.object(run, "NightlyScanner", return_value=FakeScanner(fake)), patch.object(run, "run_alerts") as alerts:
                self.assertEqual(0, run.main([str(nightly_config_path), "--disable-alerts"]))
                alerts.assert_not_called()
            with patch.object(run, "NightlyScanner", return_value=FakeScanner(fake)), patch.object(run, "run_alerts", side_effect=RuntimeError("mock alert failure")), patch.object(run, "write_alert_error", return_value=temp / "alert_error.json"):
                self.assertEqual(0, run.main([str(nightly_config_path)]))


class FakeScanner:
    def __init__(self, result):
        self.result = result

    def run(self):
        return self.result


if __name__ == "__main__":
    unittest.main()
