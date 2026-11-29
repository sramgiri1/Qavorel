from projects.alphahunter.local_ops.validation_runner import run_validation
from projects.alphahunter.local_ops._common import LOCAL_OPS_OUTPUT_DIR


def test_validation_runner_produces_json_and_markdown_report():
    def runner(command, timeout, env):
        return {"success": True, "exit_code": 0, "command": command}

    result = run_validation(quick=True, skip_tests=True, skip_scanner=True, runner=runner)
    assert result["status"] in {"passed", "passed_with_warnings", "failed"}
    assert "setup_check" in result["steps"]
    assert (LOCAL_OPS_OUTPUT_DIR / "latest_validation_report.json").exists()
    assert (LOCAL_OPS_OUTPUT_DIR / "latest_validation_report.md").exists()
