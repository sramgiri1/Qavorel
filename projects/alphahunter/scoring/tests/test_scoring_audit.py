import json
import tempfile
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import GENERATED_AT, SCORING_DIR, make_temp_config

sys.path.insert(0, str(SCORING_DIR))

from scoring_engine import calculate_scores


class ScoringAuditTests(unittest.TestCase):
    def test_score_audit_file_is_created(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = make_temp_config(tempdir)
            result = calculate_scores(config_path, output_dir=Path(tempdir) / "scores", generated_at=GENERATED_AT)
            audit_path = Path(result.audit_path)
            self.assertTrue(audit_path.exists())
            audit = json.loads(audit_path.read_text(encoding="utf-8"))
        self.assertEqual("alpha_score_v1", audit["score_name"])
        self.assertIn("TEST", audit["ticker_level_status"])


if __name__ == "__main__":
    unittest.main()

