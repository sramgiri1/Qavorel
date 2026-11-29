from __future__ import annotations

import json
from pathlib import Path

from projects.alphahunter.dashboard.dashboard_renderer import generate_dashboard
from projects.alphahunter.dashboard.dashboard_screenshots import generate_dashboard_screenshots


def test_dashboard_html_renders_with_real_artifacts(tmp_path: Path) -> None:
    artifact_root = tmp_path / "output"
    _write(artifact_root / "automation/latest_automation_log.json", {"status": "success", "run_id": "run-1"})
    digest = artifact_root / "automation/digests/latest_email_digest.html"
    digest.parent.mkdir(parents=True, exist_ok=True)
    digest.write_text('<html><body><img src="cid:qavorel-sp500-banner" alt="Qavorel"></body></html>', encoding="utf-8")

    output_dir = tmp_path / "dashboard"
    outputs = generate_dashboard(output_dir=output_dir, data_mode="real_artifacts", artifact_root=artifact_root)

    assert Path(outputs["html"]).exists()
    assert Path(outputs["css"]).exists()
    assert Path(outputs["js"]).exists()
    data = json.loads(Path(outputs["data"]).read_text(encoding="utf-8"))
    assert data["dashboard_mode"] == "real_artifacts"
    assert data["latest_run_summary"]["run_id"] == "run-1"
    preview = Path(outputs["previews"]["latest_email_digest_preview"])
    assert preview.exists()
    preview_html = preview.read_text(encoding="utf-8")
    assert "cid:qavorel-sp500-banner" not in preview_html
    assert "data:image/png;base64," in preview_html


def test_screenshot_manifest_is_written_when_screenshot_requested(tmp_path: Path) -> None:
    manifest = generate_dashboard_screenshots(dashboard_url="http://127.0.0.1:1/dashboard/latest_dashboard.html", output_dir=tmp_path / "screens", contact_sheet=True)

    assert manifest["screenshots_requested"] is True
    assert len(manifest["screens"]) == 12
    assert manifest["status"] in {"passed", "warning"}


def _write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")
