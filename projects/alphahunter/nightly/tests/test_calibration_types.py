import unittest

from projects.alphahunter.nightly.calibration.calibration_types import CandidateDiagnostic, WeightSuggestion


class CalibrationTypesTests(unittest.TestCase):
    def test_calibration_types_serialize(self):
        diagnostic = CandidateDiagnostic(
            ticker="TEST",
            company_name="Test",
            brain_v2_score=80,
            base_score=75,
            confidence=0.9,
            data_quality=0.9,
            sector="Technology",
            industry="Software",
            market_cap=1000000000,
            average_dollar_volume_30d=10000000,
            distance_from_52w_high=-0.03,
            return_1m=0.1,
            return_3m=0.2,
            relative_volume_30d=1.5,
            main_positive_drivers=["momentum_confirmation"],
            main_risk_flags=[],
            missing_data=[],
            provider_warnings=[],
            quality_status="strong_candidate",
            diagnostic_notes=[],
        )
        suggestion = WeightSuggestion("s1", "risk", -5, -8, "reason", "medium", "effect")
        self.assertEqual("TEST", diagnostic.to_dict()["ticker"])
        self.assertFalse(suggestion.to_dict()["auto_apply_allowed"])


if __name__ == "__main__":
    unittest.main()

