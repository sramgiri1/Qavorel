from __future__ import annotations

from pathlib import Path

from scripts.scan_secrets import scan


def test_repo_wide_secret_scan_passes():
    assert scan() == []


def test_qavorel_scripts_exist_with_legacy_aliases():
    for name in (
        "qavorel_health.sh",
        "qavorel_run_now.sh",
        "qavorel_validate.sh",
        "alphahunter_health.sh",
        "alphahunter_run_now.sh",
        "open_report.sh",
    ):
        path = Path("scripts") / name
        assert path.exists()
        text = path.read_text(encoding="utf-8")
        if name.startswith("qavorel_") and name != "qavorel_validate.sh":
            assert "ALPHAHUNTER_PYTHON_BIN" in text or "QAVOREL_PYTHON_BIN" in text
        if name in {"qavorel_health.sh"}:
            assert "open_report.sh" in text
            assert "\nopen " not in text


def test_linux_safe_open_helper_does_not_require_macos_open():
    text = Path("scripts/open_report.sh").read_text(encoding="utf-8")
    assert "xdg-open" in text
    assert "webbrowser" in text
