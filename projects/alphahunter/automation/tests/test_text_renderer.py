import tempfile
import unittest

from projects.alphahunter.automation.digest.digest_data_loader import load_digest_data
from projects.alphahunter.automation.digest.section_builders import build_sections
from projects.alphahunter.automation.digest.text_renderer import render_text_digest

from digest_test_helpers import make_digest_config


class TextRendererTests(unittest.TestCase):
    def test_text_renderer_creates_concise_plain_text(self):
        with tempfile.TemporaryDirectory() as tempdir:
            fixture = make_digest_config(tempdir)
            config = fixture["config"]
            config["_directional_signals_enabled"] = True
            config["_include_directional_signals_in_email"] = True
            config["_core_watchlist_enabled"] = True
            config["sections"]["directional_signals"] = True
            bundle = load_digest_data(config)
            text = render_text_digest(bundle, build_sections(bundle, config), config)
        self.assertIn("Qavorel", text)
        self.assertIn("Market Intelligence Brief", text)
        self.assertIn("Executive Snapshot", text)
        self.assertIn("Signal Highlights", text)
        self.assertIn("Core 50 Watchlist", text)
        self.assertIn("Theme Watch", text)
        self.assertIn("Technical Readout", text)
        self.assertIn("Risk Desk", text)
        self.assertIn("Events Ahead", text)
        self.assertIn("Open Research Console", text)
        self.assertIn("Today's Research Setups", text)
        self.assertIn("Entry:", text)
        self.assertIn("Invalidation:", text)
        self.assertIn("R/R:", text)
        self.assertIn("Was this briefing useful?", text)
        self.assertNotIn("AlphaHunter Pre-Market Brief", text)
        self.assertNotIn("AlphaHunter", text)
        self.assertNotIn("Nightly scanner", text)
        self.assertNotIn("Submit order", text)
        self.assertNotIn("Broker order", text)
        self.assertNotIn("options contract", text)
        self.assertNotIn("Open Full Report", text)
        self.assertNotIn("Smart Alerts", text)
        self.assertNotIn("News & Catalysts", text)
        self.assertNotIn('{"', text)


if __name__ == "__main__":
    unittest.main()
