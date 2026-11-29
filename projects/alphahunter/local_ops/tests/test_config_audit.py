import json

from projects.alphahunter.local_ops.config_audit import run_config_audit
from projects.alphahunter.local_ops._common import LOCAL_OPS_OUTPUT_DIR


def test_config_audit_validates_json_configs():
    result = run_config_audit(config_paths=["projects/alphahunter/nightly/config/nightly_config.example.json"], write_outputs=True)
    assert result["config_count"] == 1
    assert result["configs"][0]["valid_json"] is True
    assert (LOCAL_OPS_OUTPUT_DIR / "config_audit.json").exists()
    assert (LOCAL_OPS_OUTPUT_DIR / "config_audit.md").exists()


def test_config_audit_detects_fake_secret_like_values(tmp_path):
    config = tmp_path / "bad.json"
    config.write_text(json.dumps({"schema_version": "1.0.0", "api_key": "fake-secret-value"}), encoding="utf-8")
    result = run_config_audit(config_paths=[str(config)], write_outputs=False)
    assert result["status"] == "failed"
    assert any("secret-like" in error for error in result["errors"])
