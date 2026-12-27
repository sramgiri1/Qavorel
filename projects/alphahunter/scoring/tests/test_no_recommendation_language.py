import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import GENERATED_AT, SCORING_DIR, make_temp_config

sys.path.insert(0, str(SCORING_DIR))

from score_explanation import contains_disallowed_language
from scoring_engine import calculate_scores


class NoRecommendationLanguageTests(unittest.TestCase):
    def test_no_disallowed_recommendation_language_appears(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = make_temp_config(tempdir)
            result = calculate_scores(config_path, output_dir=Path(tempdir) / "scores", generated_at=GENERATED_AT)
        text = json.dumps(result.scores) + json.dumps(result.errors)
        self.assertFalse(contains_disallowed_language(text))

    def test_no_evidence_package_or_agent_logic_is_added(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = make_temp_config(tempdir)
            result = calculate_scores(config_path, output_dir=Path(tempdir) / "scores", generated_at=GENERATED_AT)
        for score in result.scores:
            self.assertIsNone(score.get("evidence_package_id"))
        self.assertFalse(any("agent" in json.dumps(score).lower() for score in result.scores))


if __name__ == "__main__":
    unittest.main()

