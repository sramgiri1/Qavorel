from projects.alphahunter.local_ops.cron_check import check_cron_setup


def test_cron_check_handles_missing_cron_log_with_warning():
    result = check_cron_setup()
    assert "cron_log" in result
    assert any("cron log" in warning for warning in result["warnings"])
