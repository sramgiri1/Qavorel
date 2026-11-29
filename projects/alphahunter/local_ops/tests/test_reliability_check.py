from pathlib import Path

from projects.alphahunter.local_ops import reliability_check


def test_reliability_check_writes_core_reports(tmp_path, monkeypatch):
    monkeypatch.setattr(reliability_check, "load_dotenv_for_smart_profile", lambda: [])

    result = reliability_check.run_reliability_check(all_checks=True, output_dir=tmp_path)

    assert result["status"] in {"passed", "warnings", "failed"}
    assert (tmp_path / "latest_reliability_dashboard.json").exists()
    assert (tmp_path / "latest_reliability_dashboard.html").exists()
    assert (tmp_path / "latest_bug_ledger.json").exists()
    assert (tmp_path / "latest_smart_profile_matrix.json").exists()
    assert (tmp_path / "latest_live_lock_check.json").exists()


def test_live_lock_audit_keeps_live_profiles_locked():
    result = reliability_check._audit_live_lock("2026-06-03T00:00:00Z")

    assert result["status"] == "passed"
    assert all(item["locked"] for item in result["checks"])
    assert all(item["failed_closed"] for item in result["checks"])
    assert all(item["production_place_call"] is False for item in result["checks"])
    assert all(item["live_order"] is False for item in result["checks"])


def test_smart_profile_matrix_includes_reliability_profile(monkeypatch):
    monkeypatch.setattr(reliability_check, "_scan_report_paths_for_secrets", lambda paths: {"paths_scanned": [], "leaks_detected": False, "leaks": []})

    result = reliability_check._audit_smart_profiles("2026-06-03T00:00:00Z")
    profile_names = {item["profile"] for item in result["profiles_checked"]}

    assert "reliability" in profile_names
    assert "live-canary-1" in profile_names
    assert result["unsafe_override_blocked"] is True


def test_reliability_cli_targeted_reports(tmp_path, monkeypatch):
    monkeypatch.setattr(reliability_check, "RELIABILITY_OUT", Path(tmp_path))
    monkeypatch.setattr(reliability_check, "load_dotenv_for_smart_profile", lambda: [])

    assert reliability_check.main(["--smart-profiles"]) in {0, 2}
    assert (tmp_path / "latest_reliability_dashboard.json").exists()
