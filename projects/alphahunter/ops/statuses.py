"""Shared automation status classifications for local ops."""

from __future__ import annotations

SUCCESS_STATUSES = frozenset(
    {
        "success",
        "skipped",
        "dry_run",
        "test_email_sent",
        "digest_preview",
        "earnings_calendar_preview",
        "earnings_calendar_output_only",
        "earnings_provider_verify",
        "news_output_only",
        "sentiment_output_only",
        "ticker_analysis",
        "ticker_analysis_email_sent",
        "already_running",
        "report_copy_check",
        "stale_report_sent",
        "readiness_failure_alert_sent",
    }
)

NO_EMAIL_EXPECTED_STATUSES = frozenset(
    {
        "skipped",
        "dry_run",
        "digest_preview",
        "earnings_calendar_preview",
        "earnings_calendar_output_only",
        "earnings_provider_verify",
        "news_output_only",
        "sentiment_output_only",
        "ticker_analysis",
        "already_running",
        "report_copy_check",
    }
)
