import socket
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


UNIVERSE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UNIVERSE_DIR))

from universe_builder import build_universe
from universe_config import DEFAULT_CONFIG_PATH


class UniverseNoLiveApiRequiredTests(unittest.TestCase):
    def test_no_api_keys_are_required_and_no_socket_connections_are_made(self):
        with tempfile.TemporaryDirectory() as output_dir:
            with patch.object(socket, "create_connection") as create_connection:
                result = build_universe(
                    DEFAULT_CONFIG_PATH,
                    output_dir=output_dir,
                    generated_at="2026-05-30T15:30:00Z",
                )
                create_connection.assert_not_called()
        self.assertGreater(result.included_count, 0)
        self.assertEqual("mock", result.provider_name)


if __name__ == "__main__":
    unittest.main()
