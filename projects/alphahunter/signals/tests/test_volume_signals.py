import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from support import SIGNALS_DIR, bundle, context

sys.path.insert(0, str(SIGNALS_DIR))

from calculators.volume_signals import average_dollar_volume_30d, relative_volume_30d


class VolumeSignalTests(unittest.TestCase):
    def test_relative_volume_calculates_correctly(self):
        result = relative_volume_30d(bundle(), context()).to_dict()
        self.assertFalse(result["error_state"]["has_error"])
        self.assertEqual(1.0, result["value"]["normalized_value"])

    def test_average_dollar_volume_calculates_correctly(self):
        result = average_dollar_volume_30d(bundle(), context()).to_dict()
        self.assertFalse(result["error_state"]["has_error"])
        self.assertEqual(36000000.0, result["value"]["normalized_value"])


if __name__ == "__main__":
    unittest.main()

