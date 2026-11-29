from projects.alphahunter.nightly.directional_signals.signal_types import DirectionalSignalCandidate, DirectionalSignalRecord
from projects.alphahunter.nightly.directional_signals.signal_safety import SIGNAL_DISCLAIMER


def test_directional_signal_types_serialize():
    candidate = DirectionalSignalCandidate(ticker="TEST", company_name="Test Systems", brain_v2_score=80.0)
    assert candidate.to_dict()["ticker"] == "TEST"
    record = DirectionalSignalRecord(
        ticker="TEST",
        company_name="Test Systems",
        generated_at="2026-05-31T12:00:00Z",
        directional_signal_mode_enabled=True,
        signal="WATCH",
        signal_strength="low",
        signal_reason="Research candidate.",
        supporting_fields={},
        positive_drivers=[],
        negative_drivers=[],
        manual_checks_required=["review_report"],
        blocking_issues=[],
        brain_v2_score=80.0,
        confidence=0.7,
        data_quality=0.8,
        rank=1,
        risk_flags=[],
        missing_data=[],
        alert_context={},
        triage_context={},
        outcome_context={},
        news_catalyst_context={},
        provider_quality_context={},
        source_paths={},
        manual_confirmation_required=True,
        no_trade_execution=True,
        no_broker_integration=True,
        disclaimer=SIGNAL_DISCLAIMER,
    )
    assert record.to_dict()["manual_confirmation_required"] is True
