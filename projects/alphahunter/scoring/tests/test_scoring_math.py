import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import SCORING_DIR

sys.path.insert(0, str(SCORING_DIR))

from scoring_math import (
    calculate_confidence,
    clamp,
    collect_missing_inputs,
    confidence_band,
    normalize_positive_score,
    safe_get_signal_value,
    threshold_score,
)


class ScoringMathTests(unittest.TestCase):
    def test_clamp_limits_values_correctly(self):
        self.assertEqual(0, clamp(-2, 0, 100))
        self.assertEqual(100, clamp(120, 0, 100))

    def test_normalize_positive_score_converts_95_to_100(self):
        self.assertEqual(100, normalize_positive_score(95, 95))
        self.assertAlmostEqual(50, normalize_positive_score(47.5, 95))

    def test_threshold_score_and_signal_value(self):
        self.assertEqual(4, threshold_score(0.3, [(0, 0), (0.25, 4), (0.5, 8)]))
        signal = {"error_state": {"has_error": False}, "value": {"normalized_value": True}}
        self.assertTrue(safe_get_signal_value(signal))

    def test_confidence_score_decreases_for_missing_data_and_band_is_assigned(self):
        confidence = calculate_confidence(
            total_signals=10,
            valid_signals=5,
            missing_critical_count=1,
            missing_secondary_count=2,
            stale_data_flag=True,
            structured_error_count=3,
            validation_warning_count=2,
            config={
                "min_required_signal_coverage": 0.65,
                "missing_critical_signal_penalty": 0.1,
                "missing_secondary_signal_penalty": 0.03,
                "stale_data_penalty": 0.15,
                "structured_error_penalty": 0.05,
                "structured_error_penalty_cap": 0.25,
                "validation_warning_penalty": 0.03,
                "validation_warning_penalty_cap": 0.15,
            },
        )
        self.assertLess(confidence, 0.85)
        self.assertIn(confidence_band(confidence), {"medium", "low", "very_low"})


if __name__ == "__main__":
    unittest.main()
