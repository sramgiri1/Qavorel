from projects.alphahunter.nightly.signal_calibration.threshold_optimizer import suggest_threshold_adjustments

from signal_calibration_test_helpers import calibration_config


def test_threshold_optimizer_suggests_adjustments_when_needs_review_dominates():
    distribution = {"counts": {"BUY": 0, "NEEDS_REVIEW": 8}, "ratios": {"NEEDS_REVIEW": 0.8, "AVOID": 0.0}}
    records = [{"ticker": "AAA", "positive_evidence_score": 74, "calibrated_signal": "NEEDS_REVIEW"}]
    suggestions = suggest_threshold_adjustments(records, distribution, calibration_config())
    assert suggestions["suggestion_count"] >= 2
    assert suggestions["auto_applied"] is False
