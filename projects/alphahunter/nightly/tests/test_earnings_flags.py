import unittest

from projects.alphahunter.nightly.brain.brain_config import load_brain_config
from projects.alphahunter.nightly.brain.earnings_flags import detect_earnings_flags
from projects.alphahunter.nightly.tests.test_brain_v2_score import _candidate


class EarningsFlagTests(unittest.TestCase):
    def test_earnings_flags_work_when_date_available(self):
        candidate = _candidate("TEST", 80)
        candidate["signals"]["upcoming_earnings_date"] = "2026-06-05"
        flags = detect_earnings_flags(candidate, load_brain_config(), "2026-05-30T12:00:00Z")
        self.assertTrue(flags["upcoming_earnings_within_14d"])
        self.assertEqual(6, flags["days_until_earnings"])

    def test_earnings_flags_handle_missing_date(self):
        flags = detect_earnings_flags(_candidate("TEST", 80), load_brain_config(), "2026-05-30T12:00:00Z")
        self.assertTrue(flags["missing_earnings_date"])


if __name__ == "__main__":
    unittest.main()

