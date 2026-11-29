from __future__ import annotations

from projects.alphahunter.dashboard.dashboard_dependency_doctor import run_dashboard_dependency_doctor
from projects.alphahunter.dashboard.dashboard_config import DASHBOARD_DEPENDENCY_DOCTOR_HTML, DASHBOARD_DEPENDENCY_DOCTOR_JSON


def test_dependency_doctor_writes_report_and_remediation() -> None:
    payload = run_dashboard_dependency_doctor(check_server=False)

    assert payload["status"] in {"passed", "warnings"}
    assert any(item["name"] == "python_playwright_importable" for item in payload["checks"])
    assert "python3 -m pip install playwright" in payload["remediation"]
    assert DASHBOARD_DEPENDENCY_DOCTOR_JSON.exists()
    assert DASHBOARD_DEPENDENCY_DOCTOR_HTML.exists()
