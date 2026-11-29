import unittest

from projects.alphahunter.nightly.alerts.alert_config import load_alert_config
from projects.alphahunter.nightly.alerts.alert_renderer import ALERT_DISCLAIMER, contains_banned_language, render_alert_markdown


class AlertRendererTests(unittest.TestCase):
    def test_alert_renderer_includes_disclaimer_and_blocks_language(self):
        payload = {
            "generated_at": "2026-05-31T00:00:00Z",
            "summary": {"unsuppressed_alerts": 0, "suppressed_alerts": 0, "critical_count": 0, "important_count": 0, "watch_count": 0},
            "alerts": [],
            "suppressed_alerts": [],
        }
        markdown = render_alert_markdown(payload, [], load_alert_config())
        self.assertIn("Smart Alerts Summary", markdown)
        self.assertIn(ALERT_DISCLAIMER, markdown)
        self.assertFalse(contains_banned_language(markdown))
        self.assertTrue(contains_banned_language("This is risk-free."))


if __name__ == "__main__":
    unittest.main()
