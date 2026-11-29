import json
import tempfile
import unittest
from pathlib import Path

from projects.alphahunter.ops.email_health import check_email_health

from ops_test_helpers import make_ops_config


class EmailHealthTests(unittest.TestCase):
    def test_email_health_detects_successful_email(self):
        with tempfile.TemporaryDirectory() as tempdir:
            result = check_email_health(make_ops_config(tempdir))
        self.assertEqual("healthy", result.status)

    def test_email_health_detects_failed_email(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config = make_ops_config(tempdir)
            path = Path(config["paths"]["automation_output_dir"]) / "latest_automation_log.json"
            path.write_text(json.dumps({"status": "email_failed", "scanner_success": True, "email_sent": False, "email_error": "SMTP failed"}), encoding="utf-8")
            result = check_email_health(config)
        self.assertEqual("failed", result.status)

    def test_email_health_does_not_require_email_for_report_copy_check(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config = make_ops_config(tempdir)
            path = Path(config["paths"]["automation_output_dir"]) / "latest_automation_log.json"
            path.write_text(json.dumps({"status": "report_copy_check", "scanner_success": False, "email_sent": False, "errors": []}), encoding="utf-8")
            result = check_email_health(config)

        self.assertEqual("healthy", result.status)
        self.assertEqual([], result.warnings)


if __name__ == "__main__":
    unittest.main()
