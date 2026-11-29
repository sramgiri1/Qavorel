import json

from projects.alphahunter.nightly.signal_calibration.calibration_integration import maybe_calibrate_signal_records

from signal_calibration_test_helpers import calibration_record, write_calibration_config


def test_calibration_integration_updates_directional_records_and_makes_no_provider_calls(tmp_path):
    calibration_config_path = write_calibration_config(tmp_path)
    signal_config = {
        "calibration_v2": {
            "enabled": True,
            "config_file": str(calibration_config_path),
            "use_calibrated_decision_model": True,
        }
    }
    records = [calibration_record(signal="NEEDS_REVIEW", score=72, confidence=0.74, data_quality=0.85)]
    result = maybe_calibrate_signal_records(records, signal_config, generated_at="2026-05-31T12:00:00Z")
    assert result["enabled"] is True
    assert result["summary"]["provider_calls_made"] == 0
    assert result["records"][0]["calibration_v2_enabled"] is True
    assert result["records"][0]["signal"] in {"WATCH", "BUY", "NEEDS_REVIEW"}
    assert result["records"][0]["signal_subtype"]
    assert "confidence_explanation" in result["records"][0]
    assert (tmp_path / "signal_calibration" / "latest_calibrated_signals.json").exists()
    assert (tmp_path / "signal_calibration" / "signal_distribution_diagnostics.json").exists()
    payload = json.loads((tmp_path / "signal_calibration" / "latest_calibrated_signals.json").read_text(encoding="utf-8"))
    assert payload["provider_calls_made"] == 0
