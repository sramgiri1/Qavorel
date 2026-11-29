import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from slippage_model import apply_slippage_to_price


class SlippageModelTests(unittest.TestCase):
    def test_slippage_calculation_works(self):
        self.assertAlmostEqual(100.1, apply_slippage_to_price(100, 10, "open"))
        self.assertAlmostEqual(99.9, apply_slippage_to_price(100, 10, "reduce"))


if __name__ == "__main__":
    unittest.main()
