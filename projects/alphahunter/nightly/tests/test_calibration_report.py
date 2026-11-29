import json

from projects.alphahunter.nightly.signal_calibration.calibration_report import write_calibration_outputs

from signal_calibration_test_helpers import calibration_config


def test_calibration_report_outputs_are_written(tmp_path):
    config = calibration_config({
        "output": {
            "calibrated_signals_json": str(tmp_path / "latest_calibrated_signals.json"),
            "calibrated_signals_md": str(tmp_path / "latest_calibrated_signals.md"),
            "calibration_summary_json": str(tmp_path / "latest_signal_calibration_summary.json"),
            "calibration_report_md": str(tmp_path / "latest_signal_calibration_report.md"),
            "signal_distribution_diagnostics_json": str(tmp_path / "signal_distribution_diagnostics.json"),
            "threshold_suggestions_json": str(tmp_path / "threshold_suggestions.json"),
            "threshold_suggestions_md": str(tmp_path / "threshold_suggestions.md"),
        }
    })
    payload = {
        "generated_at": "2026-05-31T12:00:00Z",
        "calibrated_records": [{"ticker": "AAA", "original_signal": "NEEDS_REVIEW", "calibrated_signal": "WATCH", "signal_changed": True, "positive_evidence_score": 60, "negative_evidence_score": 10, "data_reliability_score": 80}],
        "summary": {"candidate_count": 1, "signal_changed_count": 1, "distribution": {"counts": {"WATCH": 1}, "ratios": {"WATCH": 1.0}, "healthy_distribution": True}, "provider_calls_made": 0},
        "distribution_diagnostics": {"subtype_counts": {"early_setup": 1}, "grade_counts": {"C": 1}},
        "threshold_suggestions": {"suggestion_count": 0, "suggestions": [], "auto_applied": False},
        "warnings": [],
        "errors": [],
    }
    paths = write_calibration_outputs(payload, config)
    assert (tmp_path / "latest_calibrated_signals.json").exists()
    assert (tmp_path / "latest_signal_calibration_report.md").exists()
    assert (tmp_path / "signal_distribution_diagnostics.json").exists()
    summary = json.loads((tmp_path / "latest_signal_calibration_summary.json").read_text(encoding="utf-8"))
    assert summary["candidate_count"] == 1
    assert "calibration_report_md" in paths
