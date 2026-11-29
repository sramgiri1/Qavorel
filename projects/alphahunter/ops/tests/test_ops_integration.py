import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from projects.alphahunter.automation._runner_impl import main
from projects.alphahunter.automation.automation_config import load_config
from projects.alphahunter.ops.ops_integration import finalize_ops_run

from ops_test_helpers import make_ops_config, write_config


class OpsIntegrationTests(unittest.TestCase):
    def test_run_premarket_supports_health_check_only(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path, ops_config = _make_automation_config(tempdir)
            code = main(["--config", str(config_path), "--ops-config", str(ops_config), "--health-check-only"])
        self.assertEqual(0, code)

    def test_run_premarket_supports_disable_ops_monitoring(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path, _ = _make_automation_config(tempdir)
            code = main(["--config", str(config_path), "--dry-run", "--disable-ops-monitoring"])
        self.assertEqual(0, code)

    def test_run_premarket_supports_clear_stale_lock(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path, ops_config = _make_automation_config(tempdir)
            code = main(["--config", str(config_path), "--ops-config", str(ops_config), "--clear-stale-lock"])
        self.assertEqual(0, code)

    def test_run_premarket_supports_rotate_logs(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path, ops_config = _make_automation_config(tempdir)
            code = main(["--config", str(config_path), "--ops-config", str(ops_config), "--rotate-logs"])
        self.assertEqual(0, code)

    def test_existing_premarket_test_email_still_works_without_real_email(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path, ops_config = _make_automation_config(tempdir)
            with patch("smtplib.SMTP") as smtp:
                code = main(["--config", str(config_path), "--ops-config", str(ops_config), "--test-email", "--dry-run"])
        self.assertEqual(0, code)
        smtp.assert_not_called()

    def test_report_copy_check_does_not_trigger_failure_notification(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path, ops_config_path = _make_automation_config(tempdir)
            automation_config = json.loads(Path(config_path).read_text(encoding="utf-8"))
            ops_config = json.loads(Path(ops_config_path).read_text(encoding="utf-8"))
            automation_config["_ops_context"] = {
                "enabled": True,
                "ops_config": ops_config,
                "lock_status": None,
                "no_failure_email": False,
            }
            log_payload = {
                "status": "report_copy_check",
                "scanner_success": False,
                "email_sent": False,
                "email_dry_run": False,
                "errors": [],
                "warnings": [],
            }
            log_path = Path(ops_config["paths"]["automation_output_dir"]) / "latest_automation_log.json"
            log_path.write_text(json.dumps(log_payload), encoding="utf-8")
            with patch("projects.alphahunter.ops.ops_integration.send_failure_notification") as notifier:
                paths = finalize_ops_run(automation_config, log_payload, "report_copy_check")

            notifier.assert_not_called()
            health = json.loads(Path(paths["latest_health_json"]).read_text(encoding="utf-8"))
            self.assertNotIn("failure_notification", health)
            self.assertIsNone(health["run"]["failed_step"])
            self.assertEqual("healthy", health["email_health"]["status"])


def _make_automation_config(tempdir: str):
    temp = Path(tempdir)
    ops_config_dict = make_ops_config(tempdir)
    ops_config = write_config(tempdir, ops_config_dict)
    scanner = temp / "mock_scanner.py"
    nightly = temp / "nightly"
    scanner.write_text(
        "import pathlib\n"
        f"out = pathlib.Path({str(nightly)!r}); out.mkdir(parents=True, exist_ok=True)\n"
        "(out/'latest_report.json').write_text('{\"tickers_scanned\":1,\"passed_filters\":1,\"top_25\":[]}')\n"
        "(out/'latest_report.md').write_text('# Report')\n"
        "(out/'top_25.json').write_text('[]')\n"
        "(out/'run_log.json').write_text('{\"status\":\"ok\"}')\n",
        encoding="utf-8",
    )
    config = load_config()
    config["scanner_command"] = f"{sys.executable} {scanner}"
    config["nightly_output_dir"] = str(nightly)
    config["automation_output_dir"] = str(temp / "automation")
    config["email"]["dry_run"] = True
    config["ops_monitoring"]["config_file"] = str(ops_config)
    config.pop("_config_path", None)
    config_path = temp / "automation_config.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    return config_path, ops_config


if __name__ == "__main__":
    unittest.main()
