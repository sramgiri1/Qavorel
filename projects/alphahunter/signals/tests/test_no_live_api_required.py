import socket
import tempfile
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

from support import GENERATED_AT, SIGNALS_DIR, make_temp_signal_config

sys.path.insert(0, str(SIGNALS_DIR))

from signal_engine import calculate_signals


class SignalNoLiveApiRequiredTests(unittest.TestCase):
    def test_no_api_keys_are_required_and_no_socket_connections_are_made(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = make_temp_signal_config(tempdir)
            with patch.object(socket, "create_connection") as create_connection:
                result = calculate_signals(
                    config_path,
                    output_dir=Path(tempdir) / "signals",
                    generated_at=GENERATED_AT,
                )
                create_connection.assert_not_called()
        self.assertEqual("mock", result.signal_config_used["provider_name"])
        self.assertGreater(len(result.signals), 0)


if __name__ == "__main__":
    unittest.main()

