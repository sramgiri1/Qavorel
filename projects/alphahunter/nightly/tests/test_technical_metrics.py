from projects.alphahunter.nightly.technical_performance.technical_metrics import calculate_cohort_metrics

from technical_performance_test_helpers import completed_window


def test_metrics_calculate_average_return_hit_rate_and_drawdown():
    rows = [
        completed_window(forward_return=0.10, max_drawdown=-0.02),
        completed_window("2026-01-02:XYZ", "XYZ", forward_return=-0.04, max_drawdown=-0.08),
        {"event_id": "pending", "ticker": "PEN", "window_name": "one_day", "status": "pending"},
        {"event_id": "unavailable", "ticker": "UNA", "window_name": "one_day", "status": "unavailable"},
    ]
    metrics = calculate_cohort_metrics("test", "technical_label", "one_day", rows, minimum_completed=2)

    assert metrics["completed_count"] == 2
    assert metrics["pending_count"] == 1
    assert metrics["unavailable_count"] == 1
    assert metrics["average_return"] == 0.03
    assert metrics["hit_rate"] == 0.5
    assert metrics["average_max_drawdown"] == -0.05
    assert metrics["limited_sample_warning"] is False
