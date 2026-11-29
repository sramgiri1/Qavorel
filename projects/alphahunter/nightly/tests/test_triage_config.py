import unittest

from projects.alphahunter.nightly.triage.triage_config import load_triage_config, triage_enabled


class TriageConfigTests(unittest.TestCase):
    def test_triage_config_loads(self):
        config = load_triage_config()
        self.assertEqual("alphahunter_m7_watchlist_triage", config["triage_name"])
        self.assertIn("thresholds", config)

    def test_triage_enabled_respects_flags(self):
        self.assertTrue(triage_enabled({"use_watchlist_triage": True}, {"enabled": True}))
        self.assertFalse(triage_enabled({"use_watchlist_triage": False}, {"enabled": True}))


if __name__ == "__main__":
    unittest.main()
