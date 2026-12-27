from __future__ import annotations

import json
import threading
import urllib.request
from pathlib import Path

from projects.alphahunter.automation.digest.digest_safety import scan_dashboard_ui_copy
from projects.alphahunter.dashboard.dashboard_renderer import generate_dashboard_mockup
from projects.alphahunter.dashboard.dashboard_server import create_dashboard_server
from projects.alphahunter.dashboard.dashboard_state_builder import build_mock_dashboard_state


def test_dashboard_readme_documents_action_server_and_token_security():
    text = Path("projects/alphahunter/dashboard/README.md").read_text(encoding="utf-8")
    assert "--dashboard-actions-enabled" in text
    assert "session token" in text
    assert "read-only" not in text.lower()
    assert "Place-from-preview" in text or "place bridge" in text.lower()


def test_dashboard_vendors_ag_grid_with_sri_and_csp(tmp_path: Path):
    outputs = generate_dashboard_mockup(output_dir=tmp_path)
    html = Path(outputs["html"]).read_text(encoding="utf-8")
    assert "cdn.jsdelivr.net" not in html
    assert "vendor/ag-grid/ag-grid-community.min.js" in html
    assert "integrity=" in html
    assert "crossorigin=" in html
    assert (tmp_path / "vendor" / "ag-grid" / "ag-grid-community.min.js").exists()

    root = tmp_path / "serve"
    (root / "dashboard").mkdir(parents=True)
    (root / "dashboard" / "latest_dashboard.html").write_text(html, encoding="utf-8")
    server = create_dashboard_server(port=0, output_root=root, actions_enabled=False)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        _, port = server.server_address
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/dashboard/latest_dashboard.html", timeout=3) as response:
            csp = response.headers.get("Content-Security-Policy") or ""
            assert "default-src 'self'" in csp
            assert "script-src 'self'" in csp
    finally:
        server.shutdown()
        server.server_close()


def test_confirmation_phrases_follow_manifest_counts_and_place_bridge_stays_disabled(tmp_path: Path):
    outputs = generate_dashboard_mockup(output_dir=tmp_path)
    js = Path(outputs["js"]).read_text(encoding="utf-8")
    html = Path(outputs["html"]).read_text(encoding="utf-8")
    data = json.loads(Path(outputs["data"]).read_text(encoding="utf-8"))
    phrase = data["sandbox"]["buyPlace"]["confirmationPhrase"]
    assert phrase.startswith("PLACE SANDBOX ")
    assert phrase != "PLACE SANDBOX 10 ORDERS" or data["sandbox"]["buyPlace"]["confirmationPhrase"].endswith("ORDERS")
    assert "PLACE SANDBOX 10 ORDERS" not in js
    assert "expectedConfirmationPhrase" in js
    assert "placeBridgeAvailable" in js
    assert "PLACE SANDBOX 10 ORDERS" not in html
    assert data["sandbox"]["buyPlace"]["placeBridgeAvailable"] is False
    assert data["sandbox"]["sellPlace"]["placeBridgeAvailable"] is False


def test_research_ui_copy_uses_research_labels_and_banned_phrase_scan(tmp_path: Path):
    outputs = generate_dashboard_mockup(output_dir=tmp_path)
    js = Path(outputs["js"]).read_text(encoding="utf-8")
    data = json.loads(Path(outputs["data"]).read_text(encoding="utf-8"))
    research_blob = json.dumps(data.get("research", {}))
    assert "Sandbox Eligible" not in js
    assert "Pullback buy zone" not in research_blob
    assert "Research Setup Ready" in js
    assert scan_dashboard_ui_copy(research_blob) == []
    mock = build_mock_dashboard_state().to_dict()
    assert scan_dashboard_ui_copy(json.dumps(mock.get("research", {}))) == []
