import json
from pathlib import Path

from projects.alphahunter.nightly.technical_performance.technical_performance_report import (
    build_calibration_suggestions,
    build_summary,
    write_technical_performance_outputs,
)

from technical_performance_test_helpers import completed_window, make_config


def test_calibration_suggestions_are_generated_but_not_applied():
    cohorts = [
        {
            "cohort_name": "BUY + Strong Technical Confirmation",
            "window_name": "one_week",
            "completed_count": 3,
            "average_return": 0.04,
            "average_max_drawdown": -0.01,
        }
    ]
    suggestions = build_calibration_suggestions(cohorts, {"metrics": {"minimum_completed_windows_for_suggestion": 2}})

    assert suggestions
    assert all(item["apply_automatically"] is False for item in suggestions)


def test_performance_report_json_markdown_and_summary_are_written(tmp_path):
    config = make_config(tmp_path)
    windows = [completed_window()]
    cohorts = [{"cohort_name": "Strong Technical Confirmation", "cohort_type": "technical_label", "window_name": "one_day", "completed_count": 1, "average_return": 0.05, "hit_rate": 1.0, "limited_sample_warning": False}]
    suggestions = build_calibration_suggestions(cohorts, {"metrics": {"minimum_completed_windows_for_suggestion": 2}})
    summary = build_summary("2026-01-02T09:00:00Z", config, [{"event_id": "2026-01-02:ABC"}], 1, windows, cohorts, [], [], suggestions, [], [])
    payload = {
        "generated_at": "2026-01-02T09:00:00Z",
        "summary": summary,
        "events": [{"event_id": "2026-01-02:ABC"}],
        "outcome_windows": windows,
        "cohorts": cohorts,
        "alignment_performance": [],
        "indicator_effectiveness": [],
        "calibration_suggestions": suggestions,
    }
    paths = write_technical_performance_outputs(payload, config)

    assert Path(paths["latest_technical_performance_json"]).exists()
    assert Path(paths["latest_technical_performance_md"]).exists()
    assert Path(paths["latest_technical_performance_summary_json"]).exists()
    assert Path(paths["technical_alignment_performance_json"]).exists()
    assert Path(paths["technical_indicator_effectiveness_json"]).exists()
    assert Path(paths["technical_calibration_suggestions_md"]).exists()
    assert "Technical Performance Summary" in Path(paths["latest_technical_performance_md"]).read_text(encoding="utf-8")
    assert json.loads(Path(paths["latest_technical_performance_summary_json"]).read_text(encoding="utf-8"))["provider_calls_made"] == 0
