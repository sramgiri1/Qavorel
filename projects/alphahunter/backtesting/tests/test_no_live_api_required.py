import socket
import tempfile
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import BACKTESTING_DIR, GENERATED_AT, make_temp_config

sys.path.insert(0, str(BACKTESTING_DIR))
from backtest_engine import run_backtest


class NoLiveApiRequiredTests(unittest.TestCase):
    def test_no_api_keys_are_required(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = make_temp_config(tempdir)
            result = run_backtest(config_path=config_path, output_dir=Path(tempdir) / "backtests", generated_at=GENERATED_AT)
        self.assertEqual("passed", result.validation_status)

    def test_no_live_api_calls_are_made(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = make_temp_config(tempdir)
            with patch.object(socket, "socket", side_effect=AssertionError("network call attempted")):
                result = run_backtest(config_path=config_path, output_dir=Path(tempdir) / "backtests", generated_at=GENERATED_AT)
        self.assertEqual("passed", result.validation_status)


if __name__ == "__main__":
    unittest.main()
