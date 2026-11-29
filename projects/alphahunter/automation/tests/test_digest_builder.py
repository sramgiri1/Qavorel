import json
import tempfile
import unittest

from projects.alphahunter.automation.digest.digest_builder import DigestBuilder

from digest_test_helpers import make_digest_config


class DigestBuilderTests(unittest.TestCase):
    def test_digest_builder_writes_outputs(self):
        with tempfile.TemporaryDirectory() as tempdir:
            fixture = make_digest_config(tempdir)
            result = DigestBuilder(fixture["config_path"]).build(preview=True)
            payload = json.loads((fixture["digest"] / "latest_email_digest.json").read_text(encoding="utf-8"))
            self.assertTrue(result.success)
            self.assertTrue((fixture["digest"] / "latest_email_digest.html").exists())
            self.assertTrue((fixture["digest"] / "latest_email_digest.txt").exists())
            self.assertTrue((fixture["digest"] / "latest_interactive_report.html").exists())
            self.assertIn("sections", payload)
            self.assertEqual("summary", payload["email_mode"])
            self.assertTrue(payload["interactive_report_enabled"])
            self.assertTrue(payload["interactive_report_path"].endswith("latest_interactive_report.html"))
            email_html = (fixture["digest"] / "latest_email_digest.html").read_text(encoding="utf-8")
            interactive_html = (fixture["digest"] / "latest_interactive_report.html").read_text(encoding="utf-8")
            self.assertLess(len(email_html), len(interactive_html))
            self.assertIn("Open Research Console", email_html)
            self.assertIn("Qavorel", email_html)
            self.assertIn("Market Intelligence Brief", email_html)
            self.assertNotIn("AlphaHunter", email_html)
            self.assertNotIn("AlphaHunter Pre-Market Brief", email_html)
            self.assertIn("tab-signals", interactive_html)
            self.assertIn("tab-technical", interactive_html)
            self.assertIn("tab-reports", interactive_html)
            self.assertEqual("ok", payload["status"]["scanner_status"])
            self.assertIn("generated_at", payload)


if __name__ == "__main__":
    unittest.main()
