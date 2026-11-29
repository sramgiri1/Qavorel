import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from support import SIGNALS_DIR, bundle, cloned_bundle, context

sys.path.insert(0, str(SIGNALS_DIR))

from calculators.technical_signals import price_above_50dma, simple_moving_average_50d


class TechnicalSignalTests(unittest.TestCase):
    def test_technical_signal_calculates_moving_average(self):
        result = simple_moving_average_50d(bundle(), context()).to_dict()
        self.assertFalse(result["error_state"]["has_error"])
        self.assertEqual(30, result["value"]["normalized_value"])

    def test_technical_signal_uses_adjusted_close_when_available(self):
        result = price_above_50dma(bundle(), context()).to_dict()
        self.assertFalse(result["error_state"]["has_error"])
        self.assertFalse(result["value"]["normalized_value"])
        self.assertIn("adjusted_close", result["source_inputs"][0]["field"])

    def test_technical_signal_errors_on_insufficient_prices(self):
        input_bundle = cloned_bundle()
        input_bundle.daily_prices = input_bundle.daily_prices[:10]
        result = simple_moving_average_50d(input_bundle, context()).to_dict()
        self.assertTrue(result["error_state"]["has_error"])


if __name__ == "__main__":
    unittest.main()

