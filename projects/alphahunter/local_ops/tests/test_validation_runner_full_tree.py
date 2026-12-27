from projects.alphahunter.local_ops.validation_runner import run_validation


def test_validation_runner_defaults_to_full_pytest_tree():
    captured = {}

    def runner(command, timeout, env):
        captured["command"] = command
        captured["timeout"] = timeout
        return {"success": True, "exit_code": 0, "command": command}

    run_validation(quick=False, full=False, skip_tests=False, skip_scanner=True, runner=runner)
    assert captured["command"][-1] == "scripts/run_full_pytest.py"
    assert "nightly/tests" not in " ".join(captured["command"])
