import tempfile
import unittest

from projects.alphahunter.automation.digest.digest_data_loader import load_digest_data
from projects.alphahunter.automation.digest.html_renderer import DIGEST_DISCLAIMER, render_html_digest
from projects.alphahunter.automation.digest.interactive_report_renderer import render_interactive_report
from projects.alphahunter.automation.digest.section_builders import build_sections

from digest_test_helpers import make_digest_config


class HtmlRendererTests(unittest.TestCase):
    def test_html_renderer_outputs_inline_html_and_escapes_content(self):
        with tempfile.TemporaryDirectory() as tempdir:
            fixture = make_digest_config(tempdir)
            bundle = load_digest_data(fixture["config"])
            bundle.alerts[0].title = "<script>alert(1)</script>"
            html = render_html_digest(bundle, build_sections(bundle, fixture["config"]), fixture["config"])
        self.assertIn("style=", html)
        self.assertIn(DIGEST_DISCLAIMER, html)
        self.assertIn("Open Research Console", html)
        self.assertIn("Research Setup", html)
        self.assertIn("The Thesis", html)
        self.assertIn("Plan Status", html)
        self.assertIn("Entry Zone", html)
        self.assertIn("Invalidation", html)
        self.assertIn("Reward/Risk", html)
        self.assertIn("Qavorel", html)
        self.assertIn("Market Intelligence Brief", html)
        self.assertIn("cid:qavorel-logo-horizontal", html)
        self.assertIn('alt="Qavorel — Quantified, Validated, Reliable"', html)
        self.assertIn("Market intelligence. Setup discipline. Trade readiness.", html)
        self.assertIn("text-align:center", html)
        self.assertIn("Analysis Ready", html)
        self.assertIn("data-cta", html)
        self.assertNotIn("Nightly scanner research summary", html)
        self.assertNotIn("AlphaHunter Pre-Market Brief", html)
        self.assertNotIn("AlphaHunter", html)
        self.assertNotIn("Submit order", html)
        self.assertNotIn("Broker order", html)
        self.assertNotIn("options contract", html)
        self.assertNotIn("<script>alert", html)

    def test_html_renderer_is_summary_email_and_interactive_report_has_full_tabs(self):
        with tempfile.TemporaryDirectory() as tempdir:
            fixture = make_digest_config(tempdir)
            config = fixture["config"]
            config["_directional_signals_enabled"] = True
            config["_include_directional_signals_in_email"] = True
            config["_core_watchlist_enabled"] = True
            config["sections"]["directional_signals"] = True
            bundle = load_digest_data(config)
            sections = build_sections(bundle, config)
            html = render_html_digest(bundle, sections, config)
            interactive = render_interactive_report(bundle, sections, config)
        self.assertIn("Executive Snapshot", html)
        self.assertIn("Signal Highlights", html)
        self.assertIn("Core 50 Watchlist", html)
        self.assertIn("Theme Watch", html)
        self.assertIn("Technical Readout", html)
        self.assertIn("Risk Desk", html)
        self.assertIn("Events Ahead", html)
        self.assertIn("Open Research Console", html)
        self.assertIn("Was this briefing useful?", html)
        self.assertNotIn("Positive drivers:", html)
        self.assertNotIn("Directional Signal Diagnostics", html)
        self.assertNotIn("latest_value", html)
        for label in [
            "Overview",
            "Signals",
            "Core 50",
            "Research Setups",
            "Themes",
            "Technicals",
            "Risk",
            "Catalysts",
            "Events",
            "Performance",
            "Provider",
            "Reports",
        ]:
            self.assertIn(label, interactive)
        self.assertIn("Qavorel Research Console", interactive)
        self.assertIn("data:image/png;base64", interactive)
        self.assertIn('rel="icon"', interactive)
        self.assertNotIn("this file is local", interactive)
        self.assertIn("Data / Confidence Caveats", interactive)
        self.assertLess(len(html), len(interactive))


if __name__ == "__main__":
    unittest.main()
