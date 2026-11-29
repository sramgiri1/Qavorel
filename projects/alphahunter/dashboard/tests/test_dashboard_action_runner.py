from __future__ import annotations

from pathlib import Path

from projects.alphahunter.dashboard.dashboard_action_runner import DashboardActionRunnerConfig, build_dashboard_command, run_dashboard_action
from projects.alphahunter.dashboard.dashboard_action_types import DashboardActionRequest


def test_action_runner_uses_whitelisted_module_command_templates() -> None:
    spec = build_dashboard_command("analyze_ticker", {"ticker": "CRDO", "period": "1y", "interval": "1d"})

    assert spec.args[:3][-2:] == ["-m", "projects.alphahunter.automation.run_premarket"]
    assert "--smart-profile" in spec.args
    assert "ticker-analysis" in spec.args
    assert "CRDO" in spec.args


def test_action_runner_source_never_uses_shell_true() -> None:
    text = Path("projects/alphahunter/dashboard/dashboard_action_runner.py").read_text(encoding="utf-8")
    assert "shell=True" not in text


def test_analyze_ticker_dry_run_does_not_mark_broker_calls() -> None:
    result = run_dashboard_action(
        DashboardActionRequest(action_type="analyze_ticker", payload={"ticker": "CRDO"}, action_id="test-analyze"),
        config=DashboardActionRunnerConfig(dry_run=True, auto_refresh_after_action=False),
    )

    assert result.status == "completed"
    assert result.profile == "ticker-analysis"
    assert result.broker_preview_called is False
    assert result.broker_place_called is False
    assert result.production_endpoint_used is False
