import unittest

from projects.alphahunter.nightly.brain.brain_config import load_brain_config
from projects.alphahunter.nightly.brain.breakout_flags import detect_breakout_flags
from projects.alphahunter.nightly.tests.test_brain_v2_score import _candidate


class BreakoutFlagTests(unittest.TestCase):
    def test_breakout_flags_work(self):
        candidate = _candidate("TEST", 80)
        flags = detect_breakout_flags(candidate, load_brain_config())
        self.assertTrue(flags["near_52_week_high"])
        self.assertTrue(flags["fresh_breakout_candidate"])
        self.assertFalse(flags["extended_risk_flag"])


if __name__ == "__main__":
    unittest.main()

