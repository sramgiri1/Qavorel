from __future__ import annotations

import json
from pathlib import Path

from projects.alphahunter.dashboard.dashboard_artifact_loader import load_artifact_record, load_dashboard_artifacts


def test_artifact_loader_handles_key_paths_missing_and_invalid_json(tmp_path: Path) -> None:
    root = tmp_path / "output"
    (root / "automation").mkdir(parents=True)
    (root / "automation" / "latest_automation_log.json").write_text(json.dumps({"status": "success", "consumer_secret": "hidden"}), encoding="utf-8")
    (root / "automation" / "email_quality").mkdir(parents=True)
    (root / "automation" / "email_quality" / "latest_email_quality.json").write_text("{bad json", encoding="utf-8")

    records = load_dashboard_artifacts(artifact_root=root, stale_after_minutes=240)

    assert records["automation_log"].status == "fresh"
    assert records["automation_log"].data["consumer_secret"] == "***"
    assert records["execution_fill"].status == "missing"
    assert records["email_quality"].status == "error"
    assert "JSONDecodeError" in str(records["email_quality"].error)


def test_load_artifact_record_marks_stale(tmp_path: Path) -> None:
    path = tmp_path / "latest.json"
    path.write_text("{}", encoding="utf-8")

    record = load_artifact_record("sample", path, root=tmp_path, stale_after_minutes=-1)

    assert record.exists is True
    assert record.status == "stale"
    assert record.path == "latest.json"
