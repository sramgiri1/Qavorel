from __future__ import annotations

from projects.alphahunter.dashboard.dashboard_action_preflight import preflight_dashboard_action
from projects.alphahunter.dashboard.dashboard_action_runner import DashboardActionRunnerConfig, build_dashboard_command, run_dashboard_action
from projects.alphahunter.dashboard.dashboard_action_types import DashboardActionRequest


def test_analyze_earnings_action_maps_to_safe_preview_digest_command() -> None:
    preflight = preflight_dashboard_action(
        "analyze_earnings_date",
        {
            "earnings_date": "2026-06-08",
            "earnings_session": "all",
            "earnings_calendar_source": "nasdaq",
            "earnings_risk_mode": "conservative",
            "earnings_min_price": 5,
            "earnings_min_dollar_volume": 10_000_000,
        },
    )
    assert preflight.ok

    spec = build_dashboard_command("analyze_earnings_date", preflight.normalized_payload)
    args = spec.args

    assert spec.profile == "earnings-tomorrow"
    assert "--smart-profile" in args
    assert "earnings-tomorrow" in args
    assert "--earnings-date" in args
    assert "2026-06-08" in args
    assert "--preview-digest" in args
    assert "--confirm-sandbox-batch-place" not in args
    assert "--confirm-production-preview" not in args
    assert spec.broker_place_expected is False
    assert spec.production_endpoint_expected is False


def test_earnings_dashboard_action_dry_run_never_marks_broker_calls() -> None:
    result = run_dashboard_action(
        DashboardActionRequest(action_type="post_event_earnings_recheck", payload={"earnings_date": "today"}, action_id="test-earnings-recheck"),
        config=DashboardActionRunnerConfig(dry_run=True, auto_refresh_after_action=False),
    )

    assert result.status == "completed"
    assert result.profile == "earnings-tomorrow"
    assert result.broker_preview_called is False
    assert result.broker_place_called is False
    assert result.production_endpoint_used is False
    assert result.live_orders_placed == 0


def test_earnings_action_rejects_invalid_session() -> None:
    preflight = preflight_dashboard_action("analyze_earnings_date", {"earnings_session": "shell;rm"})

    assert not preflight.ok
    assert "earnings_session" in preflight.errors[0]
