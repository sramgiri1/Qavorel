from projects.alphahunter.nightly.technical_performance.technical_cohorts import build_cohort_memberships, evaluate_cohorts

from technical_performance_test_helpers import completed_window


def test_cohorts_are_built_by_label_alignment_risk_and_sector():
    events = [
        {
            "event_id": "2026-01-02:ABC",
            "technical_label": "Strong Technical Confirmation",
            "technical_subtype": "Clean",
            "directional_signal": "BUY",
            "alignment_category": "aligned_positive",
            "sector_group": "Semiconductors",
            "technical_risks": ["technical_overextension_risk"],
        }
    ]
    memberships = build_cohort_memberships(events)

    assert "2026-01-02:ABC" in memberships["technical_label"]["Strong Technical Confirmation"]
    assert "2026-01-02:ABC" in memberships["directional_technical"]["BUY + Strong Technical Confirmation"]
    assert "2026-01-02:ABC" in memberships["alignment_category"]["aligned_positive"]
    assert "2026-01-02:ABC" in memberships["technical_risk"]["technical_overextension_risk"]
    assert "2026-01-02:ABC" in memberships["sector_technical"]["Semiconductors + Strong Technical Confirmation"]


def test_evaluate_cohorts_returns_metrics():
    events = [{"event_id": "2026-01-02:ABC", "technical_label": "Strong Technical Confirmation", "directional_signal": "BUY"}]
    rows = evaluate_cohorts(events, [completed_window()], {"metrics": {"minimum_completed_windows_for_summary": 1}})

    assert any(row["cohort_type"] == "technical_label" and row["completed_count"] == 1 for row in rows)
