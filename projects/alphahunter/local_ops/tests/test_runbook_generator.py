from projects.alphahunter.local_ops.runbook_generator import generate_runbooks


def test_runbook_generator_creates_docs(tmp_path):
    result = generate_runbooks(docs_dir=tmp_path)
    assert result["status"] == "passed"
    assert (tmp_path / "COMMAND_CHEAT_SHEET.md").exists()
    assert (tmp_path / "FAILURE_RECOVERY_PLAYBOOK.md").exists()
