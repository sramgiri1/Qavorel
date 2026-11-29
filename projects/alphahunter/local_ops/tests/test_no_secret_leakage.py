from pathlib import Path

from projects.alphahunter.local_ops.setup_check import SCRIPTS


def test_helper_scripts_exist_and_are_executable():
    for script in SCRIPTS:
        path = Path(script)
        assert path.exists()
        assert path.stat().st_mode & 0o111


def test_no_output_contains_obvious_secret_value(monkeypatch):
    monkeypatch.setenv("ALPHAHUNTER_FMP_API_KEY", "fake-secret-value")
    from projects.alphahunter.local_ops.provider_check import check_provider_setup

    assert "fake-secret-value" not in str(check_provider_setup())
