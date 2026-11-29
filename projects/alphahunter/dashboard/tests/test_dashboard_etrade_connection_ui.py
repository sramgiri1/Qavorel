from __future__ import annotations

from pathlib import Path

from projects.alphahunter.dashboard.dashboard_quality import run_dashboard_quality
from projects.alphahunter.dashboard.dashboard_renderer import generate_dashboard


def test_broker_connections_page_has_fix_connection_button(tmp_path: Path) -> None:
    outputs = generate_dashboard(output_dir=tmp_path / "dashboard", data_mode="mock_data", dashboard_actions_enabled=True, dashboard_action_token="test-token")
    js = Path(outputs["js"]).read_text(encoding="utf-8")
    data = Path(outputs["data"]).read_text(encoding="utf-8")

    assert "Broker Connections" in js
    assert "Fix E*TRADE Connection" in js
    assert "etrade_fix_connection" in js
    assert "Sandbox E*TRADE" in data
    assert "Production Preview E*TRADE" in data


def test_manual_oauth_ui_has_code_input_not_checkbox(tmp_path: Path) -> None:
    outputs = generate_dashboard(output_dir=tmp_path / "dashboard", data_mode="mock_data", dashboard_actions_enabled=True, dashboard_action_token="test-token")
    js = Path(outputs["js"]).read_text(encoding="utf-8")
    provider_source = js.split("SCREENS.providers", 1)[1].split("/* ---- REPORTS", 1)[0]

    assert "Verifier / PIN from E*TRADE" in js
    assert "Start OAuth Login" in js
    assert "etrade-verifier-input" in js
    assert "Complete Connection" in js
    assert "checkbox" not in provider_source.lower()


def test_broker_connections_quality_checks_pass(tmp_path: Path) -> None:
    outputs = generate_dashboard(output_dir=tmp_path / "dashboard", data_mode="mock_data", dashboard_actions_enabled=True, dashboard_action_token="test-token")
    quality = run_dashboard_quality(html_path=outputs["html"], js_path=outputs["js"], data_path=outputs["data"], write=False)
    passed = {item["name"] for item in quality["checks"] if item["status"] == "passed"}

    assert quality["status"] == "passed"
    assert "broker_connections_section_present" in passed
    assert "etrade_fix_connection_button_present" in passed
    assert "etrade_verifier_input_present" in passed
    assert "etrade_frontend_no_direct_api_calls" in passed
    assert "etrade_oauth_uses_post_only_dashboard_action" in passed
