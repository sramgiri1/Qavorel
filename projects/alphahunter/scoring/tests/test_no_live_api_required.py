import socket
import tempfile
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import GENERATED_AT, SCORING_DIR, make_temp_config

sys.path.insert(0, str(SCORING_DIR))

from scoring_engine import calculate_scores


class ScoringNoLiveApiRequiredTests(unittest.TestCase):
    def test_no_api_keys_are_required_and_no_socket_connections_are_made(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = make_temp_config(tempdir)
            with patch.object(socket, "create_connection") as create_connection:
                result = calculate_scores(config_path, output_dir=Path(tempdir) / "scores", generated_at=GENERATED_AT)
                create_connection.assert_not_called()
        self.assertEqual(1, result.scored_tickers)


if __name__ == "__main__":
    unittest.main()

