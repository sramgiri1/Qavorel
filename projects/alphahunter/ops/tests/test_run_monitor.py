import json
import tempfile
import unittest
from pathlib import Path

from projects.alphahunter.ops.run_monitor import monitor_run

from ops_test_helpers import make_ops_config


class RunMonitorTests(unittest.TestCase):
    def test_run_monitor_reads_automation_log(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config = make_ops_config(tempdir)
            result = monitor_run(config)
        self.assertEqual("success", result["automation_status"])

    def test_run_monitor_detects_failed_scanner(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config = make_ops_config(tempdir)
            path = Path(config["paths"]["automation_output_dir"]) / "latest_automation_log.json"
            path.write_text(json.dumps({"status": "scanner_failed", "scanner_success": False, "errors": ["timeout"]}), encoding="utf-8")
            result = monitor_run(config)
        self.assertEqual("scanner_failed", result["scanner_status"])

    def test_run_monitor_treats_report_copy_check_as_successful_utility_status(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config = make_ops_config(tempdir)
            path = Path(config["paths"]["automation_output_dir"]) / "latest_automation_log.json"
            path.write_text(json.dumps({"status": "report_copy_check", "scanner_success": False, "errors": [], "warnings": []}), encoding="utf-8")
            result = monitor_run(config)

        self.assertEqual("report_copy_check", result["automation_status"])
        self.assertIsNone(result["failed_step"])


if __name__ == "__main__":
    unittest.main()
