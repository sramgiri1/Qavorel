import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from projects.alphahunter.automation._runner_impl import main
from projects.alphahunter.automation.automation_config import load_config


class RunPremarketSmokeTests(unittest.TestCase):
    def test_runner_writes_latest_automation_log_with_mocked_scanner(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path, output_dir = _make_config(tempdir)
            code = main(["--config", str(config_path), "--force", "--skip-email"])
            log_path = output_dir / "latest_automation_log.json"
            log = json.loads(log_path.read_text(encoding="utf-8"))
        self.assertEqual(0, code)
        self.assertEqual("success", log["status"])
        self.assertFalse(log["email_sent"])

    def test_test_email_mode_does_not_run_scanner(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path, output_dir = _make_config(tempdir)
            with patch("projects.alphahunter.automation._runner_impl.run_command") as run_command:
                code = main(["--config", str(config_path), "--test-email", "--dry-run"])
            log = json.loads((output_dir / "latest_automation_log.json").read_text(encoding="utf-8"))
        self.assertEqual(0, code)
        self.assertEqual("test_email_sent", log["status"])
        run_command.assert_not_called()

    def test_skip_email_mode_does_not_send_email(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path, _ = _make_config(tempdir)
            with patch("projects.alphahunter.automation.emailer.Emailer.send_success_report") as send:
                code = main(["--config", str(config_path), "--force", "--skip-email"])
        self.assertEqual(0, code)
        send.assert_not_called()


def _make_config(tempdir: str):
    temp = Path(tempdir)
    nightly = temp / "nightly"
    automation = temp / "automation"
    scanner = temp / "mock_scanner.py"
    scanner.write_text(
        "import json, pathlib\n"
        f"out = pathlib.Path({str(nightly)!r}); out.mkdir(parents=True, exist_ok=True)\n"
        "candidate = {'ticker':'TEST','company_name':'Test Systems Inc.','score':80.0,'confidence':0.9,'reasons':['Scanner score ranked this research candidate.'],'risk_flags':['missing_fundamentals'],'missing_data':['fundamentals']}\n"
        "payload = {'generated_at':'2026-05-30T12:00:00Z','tickers_scanned':1,'passed_filters':1,'failed_filters':0,'top_25':[candidate]}\n"
        "(out/'latest_report.json').write_text(json.dumps(payload))\n"
        "(out/'latest_report.md').write_text('# Report')\n"
        "(out/'top_25.json').write_text(json.dumps([candidate]))\n"
        "(out/'run_log.json').write_text('{}')\n",
        encoding="utf-8",
    )
    config = load_config()
    config["scanner_command"] = f"{sys.executable} {scanner}"
    config["nightly_output_dir"] = str(nightly)
    config["automation_output_dir"] = str(automation)
    config["email"]["dry_run"] = True
    config.pop("_config_path", None)
    config_path = temp / "automation_config.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    return config_path, automation


if __name__ == "__main__":
    unittest.main()

