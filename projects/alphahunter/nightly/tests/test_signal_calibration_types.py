from projects.alphahunter.nightly.signal_calibration.calibration_types import (
    CalibratedSignalRecord,
    DataReliabilityResult,
    EvidenceScoreBreakdown,
    RiskSeverityResult,
    SignalDecisionResult,
)


def test_signal_calibration_types_serialize():
    evidence = EvidenceScoreBreakdown(70, 20, 80, 10, 0, 5, drivers=["breakout_watch"])
    risk = RiskSeverityResult(moderate_risks=["medium_confidence"], blocker_severity_score=18)
    reliability = DataReliabilityResult(82, "high")
    decision = SignalDecisionResult("WATCH", "low", "Valid moderate candidate.", 72)
    record = CalibratedSignalRecord(
        ticker="AAA",
        company_name="AAA Systems",
        original_signal="NEEDS_REVIEW",
        calibrated_signal=decision.calibrated_signal,
        signal_changed=True,
        signal_change_reason=decision.signal_change_reason,
        positive_evidence_score=evidence.positive_evidence_score,
        negative_evidence_score=evidence.negative_evidence_score,
        data_reliability_score=reliability.data_reliability_score,
        trend_confirmation_score=evidence.trend_confirmation_score,
        catalyst_score=evidence.catalyst_score,
        outcome_score=evidence.outcome_score,
        backtest_score=evidence.backtest_score,
        blocker_severity_score=risk.blocker_severity_score,
        final_signal_confidence=decision.final_signal_confidence,
    )
    payload = record.to_dict()
    assert payload["ticker"] == "AAA"
    assert payload["calibrated_signal"] == "WATCH"
