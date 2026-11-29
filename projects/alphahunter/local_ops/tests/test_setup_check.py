from projects.alphahunter.local_ops.setup_check import run_setup_check
from projects.alphahunter.local_ops import setup_check


def test_setup_check_detects_repo_structure():
    result = run_setup_check()
    assert result["directories"]["projects/alphahunter/nightly"] is True
    assert result["configs"]["projects/alphahunter/nightly/config/nightly_config.example.json"] is True


def test_setup_check_reports_dotenv_status():
    result = run_setup_check()
    assert "exists" in result["dotenv"]
    assert result["gitignore_env_protected"] is True


def test_setup_check_detects_missing_dotenv_with_warning(monkeypatch):
    monkeypatch.setattr(setup_check, "load_dotenv_status", lambda: {"exists": False, "paths": []})
    result = setup_check.run_setup_check()
    assert any(".env is missing" in warning for warning in result["warnings"])
