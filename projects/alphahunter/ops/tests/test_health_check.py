import json
import tempfile
import unittest
from pathlib import Path

from projects.alphahunter.ops.health_check import run_health_check

from ops_test_helpers import make_ops_config


class HealthCheckTests(unittest.TestCase):
    def test_health_check_returns_healthy_when_required_files_exist(self):
        with tempfile.TemporaryDirectory() as tempdir:
            result = run_health_check(make_ops_config(tempdir))
        self.assertEqual("healthy", result["overall_status"])

    def test_health_check_returns_failed_when_latest_report_missing(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config = make_ops_config(tempdir)
            Path(config["required_outputs"]["nightly"][0]).unlink()
            result = run_health_check(config)
        self.assertEqual("failed", result["overall_status"])

    def test_health_check_returns_degraded_when_email_failed_but_report_exists(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config = make_ops_config(tempdir)
            path = Path(config["paths"]["automation_output_dir"]) / "latest_automation_log.json"
            path.write_text(json.dumps({"status": "email_failed", "scanner_success": True, "email_sent": False, "email_error": "SMTP failed", "errors": []}), encoding="utf-8")
            result = run_health_check(config)
        self.assertEqual("degraded", result["overall_status"])

    def test_health_check_treats_report_copy_check_as_healthy_utility_run(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config = make_ops_config(tempdir)
            path = Path(config["paths"]["automation_output_dir"]) / "latest_automation_log.json"
            path.write_text(json.dumps({"status": "report_copy_check", "scanner_success": False, "email_sent": False, "errors": [], "warnings": []}), encoding="utf-8")
            result = run_health_check(config)

        self.assertEqual("healthy", result["overall_status"])
        self.assertIsNone(result["run"]["failed_step"])
        self.assertEqual("healthy", result["email_health"]["status"])


if __name__ == "__main__":
    unittest.main()
