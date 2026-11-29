from projects.alphahunter.nightly.technical_performance.technical_alignment_analysis import analyze_alignment_performance, alignment_questions_summary

from technical_performance_test_helpers import completed_window


def test_alignment_analysis_builds_directional_and_alignment_rows():
    events = [
        {
            "event_id": "2026-01-02:ABC",
            "technical_label": "Strong Technical Confirmation",
            "directional_signal": "BUY",
            "alignment_category": "aligned_positive",
        }
    ]
    rows = analyze_alignment_performance(events, [completed_window()], {"metrics": {"minimum_completed_windows_for_summary": 1}})
    categories = {row["category"] for row in rows}

    assert "aligned_positive" in categories
    assert "BUY + Strong Technical Confirmation" in categories
    assert alignment_questions_summary(rows)["buy_with_strong_technical_rows"] >= 1
