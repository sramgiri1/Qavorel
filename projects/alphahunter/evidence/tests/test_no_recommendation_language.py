import json
import tempfile
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import GENERATED_AT, EVIDENCE_DIR, make_temp_config

sys.path.insert(0, str(EVIDENCE_DIR))

from claim_builder import ClaimBuilder
from evidence_builder import build_evidence_packages


class NoRecommendationLanguageTests(unittest.TestCase):
    def test_no_banned_recommendation_language_appears(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = make_temp_config(tempdir)
            result = build_evidence_packages(config_path=config_path, output_dir=Path(tempdir) / "evidence", generated_at=GENERATED_AT)
        text = json.dumps(result.evidence_packages) + json.dumps(result.errors)
        self.assertEqual([], ClaimBuilder().banned_language_hits(text))

    def test_no_agent_or_dashboard_logic_is_added(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = make_temp_config(tempdir)
            result = build_evidence_packages(config_path=config_path, output_dir=Path(tempdir) / "evidence", generated_at=GENERATED_AT)
        text = json.dumps(result.evidence_packages).lower()
        self.assertNotIn("agent workflow", text)
        self.assertNotIn("dashboard", text)


if __name__ == "__main__":
    unittest.main()
