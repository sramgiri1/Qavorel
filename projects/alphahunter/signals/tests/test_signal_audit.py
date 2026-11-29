import json
import tempfile
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from support import GENERATED_AT, SIGNALS_DIR, make_temp_signal_config

sys.path.insert(0, str(SIGNALS_DIR))

from signal_engine import calculate_signals


class SignalAuditTests(unittest.TestCase):
    def test_signal_audit_file_is_created(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = make_temp_signal_config(tempdir)
            result = calculate_signals(config_path, output_dir=Path(tempdir) / "signals", generated_at=GENERATED_AT)
            audit_path = Path(result.audit_path)
            self.assertTrue(audit_path.exists())
            audit = json.loads(audit_path.read_text(encoding="utf-8"))
        self.assertEqual("alphahunter_core_signals_v1", audit["signal_run_name"])
        self.assertIn("TEST", audit["ticker_level_status"])
        self.assertIn("signal_counts_by_category", audit)


if __name__ == "__main__":
    unittest.main()
