from __future__ import annotations

from pathlib import Path

from projects.alphahunter.dashboard.dashboard_quality import run_dashboard_quality
from projects.alphahunter.dashboard.dashboard_renderer import generate_dashboard


def test_sandbox_trading_page_renders_preview_gated_workflows(tmp_path: Path) -> None:
    outputs = generate_dashboard(output_dir=tmp_path / "dashboard", data_mode="mock_data")
    js = Path(outputs["js"]).read_text(encoding="utf-8")

    sandbox_source = js.split("SCREENS.sandbox", 1)[1].split("/* ---- LIVE", 1)[0]
    assert "Sandbox Trading lets you preview and place sandbox-only paper buy/sell orders" not in sandbox_source
    assert "workflow-chip-row" not in sandbox_source
    assert "workflowStepper" not in sandbox_source
    assert "Candidate source" in js
    assert "Auto - risk-based sizing from configured limits" in js
    assert "Buy Preview Results" in js
    assert "No preview run yet" in js
    assert "Place Sandbox Batch Checklist" not in sandbox_source
    assert "Place Sandbox Sell Checklist" not in sandbox_source
    assert "No sell preview run yet" not in sandbox_source
    assert "Review note" not in sandbox_source
    assert "Sector headwind" not in sandbox_source
    assert "Safety Checklist" not in sandbox_source
    assert "Environment: Sandbox" not in sandbox_source
    assert "Open Action Audit" not in sandbox_source
    assert "Recent Sandbox Activity" in js
    assert "activity-row" in js
    assert "compact-table" not in sandbox_source
    assert "Production Place" not in sandbox_source
    assert "Live Place" not in sandbox_source


def test_sandbox_quality_checks_new_workflow(tmp_path: Path) -> None:
    outputs = generate_dashboard(output_dir=tmp_path / "dashboard", data_mode="mock_data")
    quality = run_dashboard_quality(html_path=outputs["html"], js_path=outputs["js"], data_path=outputs["data"], write=False)

    assert quality["status"] == "passed"
    passed = {item["name"] for item in quality["checks"] if item["status"] == "passed"}
    assert "sandbox_purpose_block_absent" in passed
    assert "sandbox_workflow_steppers_absent" in passed
    assert "sandbox_sell_filter_chips_absent" in passed
    assert "sandbox_candidate_source_present" in passed
    assert "sandbox_auto_quantity_explained" in passed
    assert "sandbox_preview_result_panel_present" in passed
    assert "sandbox_place_checklists_absent" in passed
    assert "sandbox_safety_checklist_absent" in passed
    assert "sandbox_sell_table_has_pl_return" in passed
    assert "sandbox_sell_table_lean_columns" in passed
    assert "sandbox_recent_activity_present" in passed
    assert "sandbox_recent_activity_scroll_safe" in passed
    assert "sandbox_no_production_or_live_place_buttons" in passed
