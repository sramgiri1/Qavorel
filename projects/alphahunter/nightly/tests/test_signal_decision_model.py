from projects.alphahunter.nightly.signal_calibration.calibration_types import DataReliabilityResult, EvidenceScoreBreakdown, RiskSeverityResult
from projects.alphahunter.nightly.signal_calibration.signal_decision_model import decide_signal

from signal_calibration_test_helpers import calibration_config


def _evidence(positive, negative):
    return EvidenceScoreBreakdown(positive, negative, 80, 0, 0, 0)


def _reliability(score=85, critical=None):
    return DataReliabilityResult(score, "high" if score >= 80 else "moderate", missing_critical_fields=critical or [])


def test_decision_model_assigns_buy_for_strong_clean_candidate():
    result = decide_signal(original_signal="WATCH", evidence=_evidence(76, 20), risk=RiskSeverityResult(), reliability=_reliability(), config=calibration_config())
    assert result.calibrated_signal == "BUY"


def test_strong_watch_candidate_can_upgrade_to_buy_with_limited_risk():
    risk = RiskSeverityResult(moderate_risks=["partial_data_fetch_warning", "medium_confidence"], blocker_severity_score=36)
    result = decide_signal(
        original_signal="WATCH",
        evidence=_evidence(61, 36),
        risk=risk,
        reliability=_reliability(77),
        config=calibration_config(),
        raw_score=76,
        raw_confidence=0.65,
    )
    assert result.calibrated_signal == "BUY"
    assert result.signal_subtype == "calibrated_buy"


def test_decision_model_assigns_watch_for_moderate_candidate():
    result = decide_signal(original_signal="NEEDS_REVIEW", evidence=_evidence(58, 15), risk=RiskSeverityResult(moderate_risks=["negative_free_cash_flow"], blocker_severity_score=18), reliability=_reliability(), config=calibration_config())
    assert result.calibrated_signal == "WATCH"
    assert result.signal_subtype


def test_decision_model_assigns_needs_review_for_mixed_evidence():
    result = decide_signal(original_signal="WATCH", evidence=_evidence(68, 55), risk=RiskSeverityResult(moderate_risks=["upcoming_earnings"], blocker_severity_score=18), reliability=_reliability(), config=calibration_config())
    assert result.calibrated_signal == "NEEDS_REVIEW"


def test_decision_model_assigns_needs_review_when_confidence_missing():
    reliability = DataReliabilityResult(80, "high", missing_noncritical_fields=["confidence"])
    result = decide_signal(original_signal="WATCH", evidence=_evidence(60, 15), risk=RiskSeverityResult(), reliability=reliability, config=calibration_config())
    assert result.calibrated_signal == "NEEDS_REVIEW"


def test_decision_model_assigns_sell_review_for_deterioration():
    result = decide_signal(original_signal="WATCH", evidence=_evidence(60, 76), risk=RiskSeverityResult(), reliability=_reliability(), config=calibration_config())
    assert result.calibrated_signal == "SELL_REVIEW"


def test_decision_model_preserves_sell_review_with_deterioration_context():
    result = decide_signal(
        original_signal="SELL_REVIEW",
        evidence=EvidenceScoreBreakdown(61, 36, 80, 0, 0, 0, penalties=["dropped from Top 25"]),
        risk=RiskSeverityResult(moderate_risks=["partial_data_fetch_warning", "medium_confidence"], blocker_severity_score=36),
        reliability=_reliability(77),
        config=calibration_config(),
        raw_score=73,
        raw_confidence=0.65,
    )
    assert result.calibrated_signal == "SELL_REVIEW"


def test_decision_model_assigns_sell_for_severe_deterioration():
    result = decide_signal(original_signal="WATCH", evidence=_evidence(40, 76), risk=RiskSeverityResult(), reliability=_reliability(), config=calibration_config())
    assert result.calibrated_signal == "SELL"


def test_decision_model_assigns_data_blocked_for_critical_missing_data():
    result = decide_signal(original_signal="BUY", evidence=_evidence(85, 10), risk=RiskSeverityResult(), reliability=_reliability(30, ["latest_price"]), config=calibration_config())
    assert result.calibrated_signal == "DATA_BLOCKED"
