from projects.alphahunter.nightly.technical_performance.technical_indicator_effectiveness import analyze_indicator_effectiveness

from technical_performance_test_helpers import completed_window


def test_indicator_effectiveness_uses_flags_risks_and_labels():
    events = [
        {
            "event_id": "2026-01-02:ABC",
            "technical_label": "Strong Technical Confirmation",
            "technical_subtype": "Clean",
            "indicator_flags": ["macd_positive"],
            "technical_risks": ["technical_overextension_risk"],
            "technical_conflicts": ["high_composite_but_high_risk"],
        }
    ]
    rows = analyze_indicator_effectiveness(events, [completed_window()], {"metrics": {"minimum_completed_windows_for_summary": 1}})
    flags = {row["indicator_flag"] for row in rows}

    assert "macd_positive" in flags
    assert "technical_overextension_risk" in flags
    assert "high_composite_but_high_risk" in flags
    assert "Strong Technical Confirmation - Clean" in flags
