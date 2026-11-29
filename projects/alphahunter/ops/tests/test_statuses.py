from projects.alphahunter.ops.statuses import NO_EMAIL_EXPECTED_STATUSES, SUCCESS_STATUSES


def test_earnings_local_modes_are_success_without_email():
    for status in {"earnings_calendar_preview", "earnings_calendar_output_only", "earnings_provider_verify"}:
        assert status in SUCCESS_STATUSES
        assert status in NO_EMAIL_EXPECTED_STATUSES
