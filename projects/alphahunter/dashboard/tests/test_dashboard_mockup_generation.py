from __future__ import annotations

import json
from pathlib import Path

from projects.alphahunter.dashboard.dashboard_config import SCREEN_LABELS
from projects.alphahunter.dashboard.dashboard_renderer import generate_dashboard_mockup


def test_generated_mockup_outputs_and_data_injection(tmp_path: Path) -> None:
    outputs = generate_dashboard_mockup(output_dir=tmp_path)

    html_path = Path(outputs["html"])
    css_path = Path(outputs["css"])
    js_path = Path(outputs["js"])
    data_path = Path(outputs["data"])

    assert html_path.exists()
    assert css_path.exists()
    assert js_path.exists()
    assert data_path.exists()

    html_text = html_path.read_text(encoding="utf-8")
    js_text = js_path.read_text(encoding="utf-8")
    data = json.loads(data_path.read_text(encoding="utf-8"))

    assert 'id="qavorel-dashboard-data"' in html_text
    assert "loadDashboardData" in js_text
    assert "const DATA = {" not in js_text
    assert "Embedded sample data" not in js_text
    assert data["dashboard_mode"] == "mock_data"


def test_dashboard_contains_all_screens_and_safety_copy(tmp_path: Path) -> None:
    outputs = generate_dashboard_mockup(output_dir=tmp_path)
    html_text = Path(outputs["html"]).read_text(encoding="utf-8")
    js_text = Path(outputs["js"]).read_text(encoding="utf-8")

    for label in SCREEN_LABELS:
        assert label in html_text or label in js_text

    assert html_text.count('class="nav-item"') >= 12
    assert 'class="brand-logo-img"' in html_text
    assert "data:image/png;base64," in html_text
    assert '<div class="brand-logo">Q</div>' not in html_text
    assert "lock-pill" not in html_text
    assert "sidebar-foot" not in html_text
    assert "Artifact dashboard · read only" not in html_text
    assert "Research candidates are ideas, not execution tickets" not in js_text
    assert "Many candidates have incomplete freshness data" not in js_text
    assert "data-research-filter" not in js_text
    assert 'data-action-type="run_research"' in js_text
    assert "Run Research" in js_text
    assert "mountResearchGrid" in js_text
    assert "ag-grid-community" in html_text
    assert "Place is disabled until preview passes" in js_text
    assert "Production place endpoint is disabled" in js_text
    assert "Live trading is locked" in js_text
    assert "Place Live Canary" in js_text
    assert "data-locked" in js_text
