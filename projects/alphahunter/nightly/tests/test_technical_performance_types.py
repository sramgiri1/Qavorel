from projects.alphahunter.nightly.technical_performance.technical_performance_types import (
    TechnicalCalibrationSuggestion,
    TechnicalOutcomeWindow,
    TechnicalPerformanceSummary,
    TechnicalSignalEvent,
)


def test_technical_performance_types_serialize():
    event = TechnicalSignalEvent(event_id="2026-01-02:ABC", ticker="ABC", company_name="ABC Inc.", event_date="2026-01-02", generated_at="2026-01-02T09:00:00Z")
    window = TechnicalOutcomeWindow(event_id=event.event_id, ticker="ABC", event_date="2026-01-02", window_name="one_day", trading_days=1)
    suggestion = TechnicalCalibrationSuggestion(
        suggestion_id="wait",
        suggestion_type="limited_sample",
        evidence_basis="sample too small",
        sample_size=0,
        affected_labels=[],
        suggestion="Keep collecting outcome windows.",
        confidence="low",
    )
    summary = TechnicalPerformanceSummary(
        generated_at="2026-01-02T09:00:00Z",
        technical_performance_system_name="test",
        enabled=True,
        mode="local_outputs_only",
        provider_calls_made=0,
        fmp_calls_made=0,
        local_only_mode=True,
        events_total=1,
        events_added_this_run=1,
        outcome_windows_total=1,
        completed_windows=0,
        pending_windows=1,
        unavailable_windows=0,
        technical_label_cohort_count=1,
        alignment_cohort_count=1,
        indicator_effectiveness_count=1,
    )
    assert event.to_dict()["ticker"] == "ABC"
    assert window.to_dict()["status"] == "pending"
    assert suggestion.to_dict()["apply_automatically"] is False
    assert summary.to_dict()["provider_calls_made"] == 0
