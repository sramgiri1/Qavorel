import unittest

from projects.alphahunter.nightly.brain.brain_config import load_brain_config
from projects.alphahunter.nightly.calibration.weight_diagnostics import build_weight_suggestions
from projects.alphahunter.nightly.tests.test_candidate_diagnostics import _candidate


class WeightDiagnosticsTests(unittest.TestCase):
    def test_weight_diagnostics_produces_suggestions_without_auto_apply(self):
        candidates = [_candidate(f"T{i}", 80) for i in range(6)]
        for item in candidates:
            item["confidence"] = 0.5
            item["risk_flags"] = ["missing_fundamentals"]
        suggestions = build_weight_suggestions(candidates, load_brain_config(), {"quality_grade": "weak"})
        self.assertTrue(suggestions)
        self.assertTrue(all(not item.auto_apply_allowed for item in suggestions))


if __name__ == "__main__":
    unittest.main()

