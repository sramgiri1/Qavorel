import json
from pathlib import Path

from projects.alphahunter.nightly.technical_performance.technical_performance_config import load_technical_performance_config, technical_performance_enabled


def test_technical_performance_config_loads():
    config = load_technical_performance_config()
    assert config["technical_performance_system_name"] == "alphahunter_m19_technical_signal_outcome_tracking"
    assert config["provider_calls_allowed"] is False
    assert config["integration"]["do_not_change_directional_signals"] is True


def test_technical_performance_enabled_respects_flags(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"enabled": True}), encoding="utf-8")
    config = load_technical_performance_config(path)
    assert technical_performance_enabled({"use_technical_performance_tracking": True}, config) is True
    assert technical_performance_enabled({"use_technical_performance_tracking": False}, config) is False
    assert technical_performance_enabled({"use_technical_performance_tracking": True}, {"enabled": False}) is False
