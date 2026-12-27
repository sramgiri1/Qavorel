import tempfile
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import GENERATED_AT, PROVIDERS_DIR, SCORING_DIR, make_temp_config

for path in [SCORING_DIR, PROVIDERS_DIR]:
    sys.path.insert(0, str(path))

from normalization.schema_validator import validate_record
from scoring_engine import calculate_scores


class ScoreOutputSchemaTests(unittest.TestCase):
    def test_score_outputs_validate_against_phase1_score_schema(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = make_temp_config(tempdir)
            result = calculate_scores(config_path, output_dir=Path(tempdir) / "scores", generated_at=GENERATED_AT)
        for score in result.scores:
            self.assertEqual([], validate_record(score, "score.schema.json"))

    def test_score_outputs_include_required_fields(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = make_temp_config(tempdir)
            result = calculate_scores(config_path, output_dir=Path(tempdir) / "scores", generated_at=GENERATED_AT)
        score = result.scores[0]
        self.assertGreater(len(score["raw_signal_values"]), 0)
        self.assertGreater(len(score["formulas_used"]), 0)
        self.assertIn("missing_data_notes", score)
        self.assertIn("confidence", score)
        self.assertIn("data_quality", score)


if __name__ == "__main__":
    unittest.main()

