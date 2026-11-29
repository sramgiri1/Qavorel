from projects.alphahunter.nightly.signal_calibration.calibration_config import load_signal_calibration_config


def test_signal_calibration_config_loads():
    config = load_signal_calibration_config()
    assert config["calibration_name"] == "alphahunter_m17_directional_signal_calibration_v2"
    assert config["provider_calls_allowed"] is False
    assert config["mode"] == "local_outputs_only"
    assert "weights" in config
    assert "thresholds" in config
