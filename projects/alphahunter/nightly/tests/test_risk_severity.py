from projects.alphahunter.nightly.signal_calibration.risk_severity import classify_risk_severity

from signal_calibration_test_helpers import calibration_config, calibration_record, severe_risk_catalyst


def test_negative_free_cash_flow_is_moderate():
    result = classify_risk_severity(calibration_record(risk_flags=["negative_free_cash_flow"]), calibration_config())
    assert "negative_free_cash_flow" in result.moderate_risks
    assert not result.severe_blockers


def test_partial_data_warning_is_moderate():
    result = classify_risk_severity(calibration_record(risk_flags=["partial_data_fetch_warning"]), calibration_config())
    assert "partial_data_fetch_warning" in result.moderate_risks
    assert not result.severe_blockers


def test_single_moderate_risk_does_not_create_avoid_blocker():
    result = classify_risk_severity(calibration_record(risk_flags=["high_debt_to_equity"]), calibration_config())
    assert result.blocker_severity_score < 80
    assert not result.severe_blockers


def test_legal_regulatory_risk_is_severe():
    result = classify_risk_severity(calibration_record(catalysts=[severe_risk_catalyst("legal_regulatory_risk")]), calibration_config())
    assert "legal_regulatory_risk" in result.severe_blockers
    assert result.blocker_severity_score >= 45
