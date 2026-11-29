import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import SCORING_DIR, bundle, context

sys.path.insert(0, str(SCORING_DIR))

from components.volume_accumulation_score import calculate


class VolumeAccumulationScoreTests(unittest.TestCase):
    def test_volume_accumulation_score_calculates_correctly(self):
        result = calculate(bundle(), context())
        self.assertEqual(4, result.raw_score)


if __name__ == "__main__":
    unittest.main()

