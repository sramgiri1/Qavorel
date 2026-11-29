import unittest

from projects.alphahunter.nightly.calibration.calibration_config import load_calibration_config
from projects.alphahunter.nightly.calibration.candidate_diagnostics import diagnose_candidate


class CandidateDiagnosticsTests(unittest.TestCase):
    def test_candidate_diagnostics_classify_statuses_and_flags(self):
        thresholds = load_calibration_config()["thresholds"]
        strong = diagnose_candidate(_candidate("STRONG", 85), thresholds)
        reasonable = diagnose_candidate(_candidate("OK", 60), thresholds)
        needs = _candidate("NEEDS", 75)
        needs["risk_flags"] = ["missing_fundamentals"]
        low_conf = _candidate("LOWCONF", 82)
        low_conf["confidence"] = 0.4
        low_quality = _candidate("LOWQ", 80)
        low_quality["signals"]["provider_quality_score"] = 0.4
        extreme = _candidate("EXTREME", 80)
        extreme["signals"]["price_return_1m"] = 0.8
        far = _candidate("FAR", 80)
        far["signals"]["distance_from_52_week_high"] = -0.5
        conflict = _candidate("CONFLICT", 80)
        conflict["signals"]["provider_conflicts"] = ["market cap conflict"]
        self.assertEqual("strong_candidate", strong.quality_status)
        self.assertEqual("reasonable_candidate", reasonable.quality_status)
        self.assertIn(diagnose_candidate(needs, thresholds).quality_status, {"needs_review", "high_risk"})
        self.assertEqual("likely_false_positive", diagnose_candidate(low_conf, thresholds).quality_status)
        self.assertEqual("low_quality_data", diagnose_candidate(low_quality, thresholds).quality_status)
        self.assertIn("extreme_1m_momentum", diagnose_candidate(extreme, thresholds).diagnostic_notes)
        self.assertIn("far_below_52w_high", diagnose_candidate(far, thresholds).diagnostic_notes)
        self.assertIn("provider_conflict_warning", diagnose_candidate(conflict, thresholds).diagnostic_notes)


def _candidate(ticker, score):
    return {
        "ticker": ticker,
        "company_name": ticker,
        "score": score,
        "confidence": 0.9,
        "signals": {
            "sector": "Technology",
            "industry": "Software",
            "market_cap": 1000000000,
            "average_dollar_volume_30d": 12000000,
            "distance_from_52_week_high": -0.04,
            "price_return_1m": 0.1,
            "price_return_3m": 0.2,
            "relative_volume_30d": 1.4,
            "provider_quality_score": 0.9,
            "price_above_200dma": True,
            "provider_warnings": [],
            "provider_conflicts": [],
        },
        "brain_v2": {"brain_v2_score": score, "positive_drivers": ["momentum_confirmation"]},
        "risk_flags": [],
        "missing_data": [],
        "tailwind": {"category": "datacenter"},
    }


if __name__ == "__main__":
    unittest.main()
