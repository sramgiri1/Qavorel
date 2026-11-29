from projects.alphahunter.nightly.signal_calibration.signal_distribution import analyze_distribution

from signal_calibration_test_helpers import calibration_config


def test_distribution_warning_when_needs_review_dominates():
    records = [{"calibrated_signal": "NEEDS_REVIEW"} for _ in range(8)] + [{"calibrated_signal": "WATCH"} for _ in range(2)]
    result = analyze_distribution(records, calibration_config())
    assert "needs_review_dominates" in result.warning_flags
    assert result.healthy_distribution is False
