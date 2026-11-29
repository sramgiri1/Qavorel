from projects.alphahunter.nightly.signal_calibration.data_reliability import score_data_reliability
from projects.alphahunter.nightly.signal_calibration.evidence_scoring import score_evidence
from projects.alphahunter.nightly.signal_calibration.risk_severity import classify_risk_severity

from signal_calibration_test_helpers import calibration_config, calibration_record, positive_catalyst


def test_evidence_scoring_produces_positive_score_for_strong_candidate():
    config = calibration_config()
    record = calibration_record(score=91, confidence=0.86, data_quality=0.9, catalysts=[positive_catalyst()], buckets=["breakout_watch", "confirmed_watchlist"])
    risk = classify_risk_severity(record, config)
    reliability = score_data_reliability(record, config)
    evidence = score_evidence(record, config, risk, reliability)
    assert evidence.positive_evidence_score >= 72
    assert "positive_catalyst" in evidence.drivers
    assert "confirmed_watchlist" in evidence.drivers


def test_evidence_scoring_produces_negative_score_for_weak_candidate():
    config = calibration_config()
    record = calibration_record(score=52, confidence=0.45, data_quality=0.5, risk_flags=["negative_free_cash_flow"], price_above_200dma=False)
    risk = classify_risk_severity(record, config)
    reliability = score_data_reliability(record, config)
    evidence = score_evidence(record, config, risk, reliability)
    assert evidence.negative_evidence_score >= 30
    assert "price below 200DMA" in evidence.penalties
