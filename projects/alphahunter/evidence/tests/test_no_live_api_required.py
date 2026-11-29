import socket
import tempfile
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import GENERATED_AT, EVIDENCE_DIR, make_temp_config

sys.path.insert(0, str(EVIDENCE_DIR))

from evidence_builder import build_evidence_packages


class NoLiveApiRequiredTests(unittest.TestCase):
    def test_no_api_keys_are_required(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = make_temp_config(tempdir)
            result = build_evidence_packages(config_path=config_path, output_dir=Path(tempdir) / "evidence", generated_at=GENERATED_AT)
        self.assertEqual(2, result.packages_created)

    def test_no_live_api_calls_are_made(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = make_temp_config(tempdir)
            with patch.object(socket, "socket", side_effect=AssertionError("network call attempted")):
                result = build_evidence_packages(config_path=config_path, output_dir=Path(tempdir) / "evidence", generated_at=GENERATED_AT)
        self.assertEqual(2, result.packages_created)


if __name__ == "__main__":
    unittest.main()
