import json

from projects.alphahunter.nightly.directional_signals.signal_config import directional_signals_enabled, load_signal_config


def test_directional_signal_config_loads(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"enabled": True, "explicit_opt_in_required": True, "environment_flag": "ALPHAHUNTER_DIRECTIONAL_SIGNALS"}), encoding="utf-8")
    assert load_signal_config(path)["enabled"] is True


def test_directional_signals_disabled_without_opt_in(monkeypatch):
    monkeypatch.delenv("ALPHAHUNTER_DIRECTIONAL_SIGNALS", raising=False)
    config = {"enabled": True, "explicit_opt_in_required": True, "environment_flag": "ALPHAHUNTER_DIRECTIONAL_SIGNALS"}
    assert directional_signals_enabled({"use_directional_signals": True}, config) is False


def test_directional_signals_enabled_by_env(monkeypatch):
    monkeypatch.setenv("ALPHAHUNTER_DIRECTIONAL_SIGNALS", "true")
    config = {"enabled": True, "explicit_opt_in_required": True, "environment_flag": "ALPHAHUNTER_DIRECTIONAL_SIGNALS"}
    assert directional_signals_enabled({}, config) is True


def test_directional_signals_enabled_by_cli_and_disabled_override(monkeypatch):
    monkeypatch.delenv("ALPHAHUNTER_DIRECTIONAL_SIGNALS", raising=False)
    config = {"enabled": True, "explicit_opt_in_required": True, "environment_flag": "ALPHAHUNTER_DIRECTIONAL_SIGNALS"}
    assert directional_signals_enabled({}, config, explicit_cli_opt_in=True) is True
    assert directional_signals_enabled({}, config, explicit_cli_opt_in=True, disabled=True) is False
