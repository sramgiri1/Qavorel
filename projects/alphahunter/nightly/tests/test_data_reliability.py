from projects.alphahunter.nightly.signal_calibration.data_reliability import score_data_reliability

from signal_calibration_test_helpers import calibration_config, calibration_record


def test_data_reliability_blocks_critical_missing_price():
    result = score_data_reliability(calibration_record(missing_data=["latest_price"]), calibration_config())
    assert "latest_price" in result.missing_critical_fields
    assert result.data_reliability_score < 65


def test_stale_noncritical_data_does_not_create_data_blocker():
    result = score_data_reliability(calibration_record(freshness_flags=["news_stale"]), calibration_config())
    assert not result.missing_critical_fields
    assert not result.stale_critical_fields
    assert "news_stale" in result.stale_noncritical_fields
    assert result.data_reliability_score >= 65
