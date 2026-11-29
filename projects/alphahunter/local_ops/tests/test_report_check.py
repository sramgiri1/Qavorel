import os
import time

from projects.alphahunter.local_ops import report_check


def test_report_check_detects_missing_report(tmp_path, monkeypatch):
    monkeypatch.setattr(report_check, "BASE_REPORTS", {"missing": str(tmp_path / "missing.md")})
    result = report_check.check_reports(stale_hours=1)
    assert result["warnings"]
    assert result["reports"]["missing"]["exists"] is False


def test_report_check_detects_stale_report(tmp_path, monkeypatch):
    report = tmp_path / "report.md"
    report.write_text("ok report content", encoding="utf-8")
    old = time.time() - 3600 * 50
    os.utime(report, (old, old))
    monkeypatch.setattr(report_check, "BASE_REPORTS", {"stale": str(report)})
    result = report_check.check_reports(stale_hours=1)
    assert result["reports"]["stale"]["stale"] is True
