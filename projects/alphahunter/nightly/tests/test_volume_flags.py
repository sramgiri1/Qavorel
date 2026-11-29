import unittest

from projects.alphahunter.nightly.brain.volume_flags import detect_volume_flags
from projects.alphahunter.nightly.tests.test_brain_v2_score import _candidate


class VolumeFlagTests(unittest.TestCase):
    def test_volume_flags_work(self):
        flags = detect_volume_flags(_candidate("TEST", 80), 5000000)
        self.assertTrue(flags["relative_volume_high"])
        self.assertTrue(flags["dollar_volume_expanding"])
        self.assertTrue(flags["liquidity_ok"])


if __name__ == "__main__":
    unittest.main()

