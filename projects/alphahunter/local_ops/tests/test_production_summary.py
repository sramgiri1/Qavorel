from projects.alphahunter.local_ops.production_summary import generate_production_summary
from projects.alphahunter.local_ops._common import LOCAL_OPS_OUTPUT_DIR


def test_production_summary_produces_readiness_summary():
    result = generate_production_summary(write_outputs=True)
    assert result["readiness_status"] in {"ready", "ready_with_warnings", "not_ready"}
    assert "next_recommended_command" in result
    assert (LOCAL_OPS_OUTPUT_DIR / "production_readiness_summary.json").exists()
    assert (LOCAL_OPS_OUTPUT_DIR / "production_readiness_summary.md").exists()
