import tempfile
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import GENERATED_AT, SCORING_DIR, make_temp_config

sys.path.insert(0, str(SCORING_DIR))

from scoring_engine import calculate_scores


class ScoringEngineTests(unittest.TestCase):
    def test_scoring_engine_reads_phase4_signals_and_phase3_universe(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = make_temp_config(tempdir)
            result = calculate_scores(config_path, output_dir=Path(tempdir) / "scores", generated_at=GENERATED_AT)
        self.assertEqual(1, result.total_tickers)
        self.assertEqual(1, result.scored_tickers)
        self.assertEqual("TEST", result.scores[0]["ticker"])

    def test_scores_are_sorted_descending_and_clamped(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = make_temp_config(tempdir)
            result = calculate_scores(config_path, output_dir=Path(tempdir) / "scores", generated_at=GENERATED_AT)
        scores = [score["total_score"] for score in result.scores]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertTrue(all(0 <= score <= 100 for score in scores))


if __name__ == "__main__":
    unittest.main()

