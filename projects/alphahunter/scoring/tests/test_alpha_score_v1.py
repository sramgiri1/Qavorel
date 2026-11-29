import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import SCORING_DIR, bundle, context

sys.path.insert(0, str(SCORING_DIR))

from alpha_score_v1 import calculate_alpha_score
from scoring_registry import build_default_scoring_registry


class AlphaScoreV1Tests(unittest.TestCase):
    def test_alpha_score_v1_calculates_formula_and_normalization(self):
        input_bundle = bundle()
        ctx = context()
        components = build_default_scoring_registry().run_all_components(input_bundle, ctx)
        result = calculate_alpha_score(input_bundle, ctx, components)
        self.assertAlmostEqual(68, result.positive_score_raw)
        self.assertAlmostEqual(68 / 95 * 100, result.positive_score_normalized)
        self.assertTrue(0 <= result.total_score <= 100)

    def test_alpha_score_record_includes_required_traceability(self):
        input_bundle = bundle()
        ctx = context()
        components = build_default_scoring_registry().run_all_components(input_bundle, ctx)
        record = calculate_alpha_score(input_bundle, ctx, components).score_record
        self.assertGreater(len(record["raw_signal_values"]), 0)
        self.assertGreater(len(record["formulas_used"]), 0)
        self.assertIn("positive_score_raw", " ".join(record["notes"]))
        self.assertIsNone(record["evidence_package_id"])


if __name__ == "__main__":
    unittest.main()

