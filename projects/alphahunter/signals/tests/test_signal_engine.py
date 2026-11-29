import tempfile
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from support import GENERATED_AT, SIGNALS_DIR, make_temp_signal_config

sys.path.insert(0, str(SIGNALS_DIR))

from signal_engine import calculate_signals


class SignalEngineTests(unittest.TestCase):
    def test_signal_engine_works_with_mock_provider_and_phase3_universe(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = make_temp_signal_config(tempdir)
            output_dir = Path(tempdir) / "signals"
            result = calculate_signals(config_path, output_dir=output_dir, generated_at=GENERATED_AT)
        self.assertEqual(1, result.total_tickers)
        self.assertEqual(1, result.successful_tickers)
        self.assertGreater(len(result.signals), 0)

    def test_signal_engine_outputs_do_not_include_scoring_or_rankings(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = make_temp_signal_config(tempdir)
            result = calculate_signals(config_path, output_dir=Path(tempdir) / "signals", generated_at=GENERATED_AT)
        serialized_names = {signal["signal_name"] for signal in result.signals}
        self.assertNotIn("alpha_score", serialized_names)
        self.assertFalse(any("rank" in signal for signal in result.signals))


if __name__ == "__main__":
    unittest.main()

