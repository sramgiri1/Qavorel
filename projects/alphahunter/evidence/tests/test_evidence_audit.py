import json
import tempfile
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import GENERATED_AT, EVIDENCE_DIR, make_temp_config

sys.path.insert(0, str(EVIDENCE_DIR))

from evidence_builder import build_evidence_packages


class EvidenceAuditTests(unittest.TestCase):
    def test_evidence_audit_file_is_created(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = make_temp_config(tempdir)
            result = build_evidence_packages(config_path=config_path, output_dir=Path(tempdir) / "evidence", generated_at=GENERATED_AT)
            audit = json.loads(Path(result.audit_path).read_text(encoding="utf-8"))
        self.assertEqual(2, audit["packages_created"])
        self.assertIn("ticker_level_status", audit)
        self.assertIn("TEST", audit["ticker_level_status"])


if __name__ == "__main__":
    unittest.main()
