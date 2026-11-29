from projects.alphahunter.local_ops.launchd_check import check_launchd_setup


def test_launchd_check_handles_missing_user_plist_with_warning():
    result = check_launchd_setup()
    assert "user_plist" in result
    assert result["launchd_example"]["exists"] is True
