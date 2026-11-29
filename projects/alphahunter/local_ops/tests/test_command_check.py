from projects.alphahunter.local_ops.command_check import check_commands


def test_command_check_handles_mocked_commands():
    calls = []

    def runner(command, timeout, env):
        calls.append(command)
        return {"success": True, "exit_code": 0, "command": command}

    result = check_commands(run_expensive=True, runner=runner)
    assert result["status"] == "passed"
    assert len(calls) >= 2


def test_command_check_records_failures():
    def runner(command, timeout, env):
        return {"success": False, "exit_code": 1, "command": command}

    result = check_commands(runner=runner)
    assert result["status"] == "failed"
    assert result["errors"]
