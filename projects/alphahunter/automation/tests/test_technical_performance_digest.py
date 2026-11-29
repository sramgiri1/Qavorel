import tempfile
import unittest

from projects.alphahunter.automation.digest.digest_data_loader import load_digest_data
from projects.alphahunter.automation.digest.html_renderer import render_html_digest
from projects.alphahunter.automation.digest.interactive_report_renderer import render_interactive_report
from projects.alphahunter.automation.digest.section_builders import build_sections

from digest_test_helpers import make_digest_config


class TechnicalPerformanceDigestTests(unittest.TestCase):
    def test_email_digest_includes_compact_technical_performance_snapshot(self):
        with tempfile.TemporaryDirectory() as tempdir:
            fixture = make_digest_config(tempdir)
            bundle = load_digest_data(fixture["config"])
            sections = build_sections(bundle, fixture["config"])
            html = render_html_digest(bundle, sections, fixture["config"])

        ids = [section.section_id for section in sections]
        self.assertIn("technical_performance", ids)
        self.assertIn("Performance Check", html)
        self.assertIn("Technical events tracked", html)
        self.assertIn("Pending windows", html)
        self.assertIn("Open performance tab", html)

    def test_interactive_report_includes_technical_performance_tab(self):
        with tempfile.TemporaryDirectory() as tempdir:
            fixture = make_digest_config(tempdir)
            bundle = load_digest_data(fixture["config"])
            sections = build_sections(bundle, fixture["config"])
            interactive = render_interactive_report(bundle, sections, fixture["config"])

        self.assertIn("Performance", interactive)
        self.assertIn("Event Store Summary", interactive)
        self.assertIn("Technical Label / Alignment Cohorts", interactive)
        self.assertIn("Indicator Effectiveness", interactive)
        self.assertIn("Calibration Suggestions", interactive)


if __name__ == "__main__":
    unittest.main()
