import unittest

from projects.alphahunter.nightly.outcomes.outcome_config import load_outcome_config, outcome_enabled


class OutcomeConfigTests(unittest.TestCase):
    def test_outcome_config_loads(self):
        config = load_outcome_config()
        self.assertEqual("alphahunter_m6_outcome_tracker", config["outcome_tracker_name"])
        self.assertIn("tracking_windows", config)

    def test_outcome_enabled_respects_flags(self):
        self.assertTrue(outcome_enabled({"use_outcome_tracking": True}, {"enabled": True}))
        self.assertFalse(outcome_enabled({"use_outcome_tracking": False}, {"enabled": True}))


if __name__ == "__main__":
    unittest.main()
