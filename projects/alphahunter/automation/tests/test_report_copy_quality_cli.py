import tempfile
import unittest
import json
from pathlib import Path

from projects.alphahunter.automation._runner_impl import main
from projects.alphahunter.automation.automation_config import load_config


class ReportCopyQualityCliTests(unittest.TestCase):
    def test_report_copy_check_runs_without_provider_calls(self):
        with tempfile.TemporaryDirectory() as tempdir:
            temp = Path(tempdir)
            config = load_config()
            config["automation_output_dir"] = str(temp / "automation")
            config["nightly_output_dir"] = str(temp / "nightly")
            config["email"]["dry_run"] = True
            config.pop("_config_path", None)
            digest_dir = temp / "automation" / "digests"
            digest_dir.mkdir(parents=True, exist_ok=True)
            (digest_dir / "latest_email_digest.html").write_text("<html><body><h1>Qavorel Market Brief</h1><div>S&P 500 Top Setups</div><div>Emerging Leaders / Pre-Breakout Watch</div><div>Latest news</div><a data-cta=\"true\">Attached Reports</a></body></html>", encoding="utf-8")
            (digest_dir / "latest_email_digest.txt").write_text("Qavorel Market Brief\nS&P 500 Top Setups\nEmerging Leaders / Pre-Breakout Watch\n", encoding="utf-8")
            (digest_dir / "latest_interactive_report.html").write_text("<html><body><h1>Qavorel Research Console</h1><p>Generated June 1, 2026, 1:30 PM ET</p></body></html>", encoding="utf-8")
            config_path = temp / "automation_config.json"
            config_path.write_text(json.dumps(config), encoding="utf-8")
            status = main(["--config", str(config_path), "--report-copy-check"])

        self.assertEqual(status, 0)


if __name__ == "__main__":
    unittest.main()
