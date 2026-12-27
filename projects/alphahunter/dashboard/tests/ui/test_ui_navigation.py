from __future__ import annotations

from projects.alphahunter.automation.digest.digest_safety import scan_dashboard_ui_copy
from projects.alphahunter.dashboard.tests.ui.conftest import CommandCenter
from projects.alphahunter.dashboard.tests.ui.helpers import SCREENS


def test_sidebar_navigation_switches_every_command_center_view(command_center: CommandCenter) -> None:
    page = command_center.page
    for screen, title in SCREENS:
        page.locator(f'.nav-item[data-screen="{screen}"]').click()
        page.wait_for_selector(f'.screen.active[data-screen-label="{screen}"]')
        assert page.locator("#topTitle").inner_text() == title
        assert page.locator(f'.nav-item[data-screen="{screen}"]').evaluate("el => el.classList.contains('active')")


def test_home_overview_shows_lock_and_action_state(command_center: CommandCenter) -> None:
    text = command_center.workspace_text()
    assert "Live Locked" in text
    assert "Production Place Disabled" in text
    assert "Actions Enabled" in text
    assert "sandbox open p/l" in text.lower()
    assert "N/A - Live Locked" in text


def test_monitor_mode_disables_actions_and_shows_banner(monitor_center: CommandCenter) -> None:
    page = monitor_center.page
    assert "Action server disabled" in monitor_center.workspace_text()
    monitor_center.goto_screen("research")
    run_button = page.locator('[data-action-type="run_research"]')
    assert run_button.is_disabled()
    monitor_center.goto_screen("home")
    assert "Actions Disabled" in monitor_center.workspace_text()
    monitor_center.diagnostics.assert_clean(page)


def test_research_earnings_sandbox_and_broker_views_show_live_data(command_center: CommandCenter) -> None:
    command_center.goto_screen("research")
    research = command_center.workspace_text()
    assert "Research Candidates" in research
    assert "GPN" in research
    assert "Research Setup Ready" in research

    command_center.goto_screen("earnings")
    earnings = command_center.workspace_text()
    assert "Earnings Analysis" in earnings
    assert "UCTT" in earnings
    assert "No Hold Through Earnings" in earnings
    assert "No setup candidates for the selected results date" in earnings

    command_center.goto_screen("sandbox")
    sandbox = command_center.workspace_text()
    assert "Sandbox Buy" in sandbox
    assert "Run Sandbox Preview" in sandbox
    assert "No preview run yet" in sandbox
    assert "GOOGL" in sandbox

    command_center.goto_screen("providers")
    providers = command_center.workspace_text()
    assert "Broker Connections" in providers
    assert "Sandbox E*TRADE" in providers
    assert "Start OAuth Login" in providers
    assert "Live trading" in providers

    command_center.goto_screen("live")
    live = command_center.workspace_text()
    assert "Live trading is locked in this build" in live
    assert "Place Live Canary" in live
    assert "Production place endpoint" in live


def test_empty_artifact_dashboard_renders_empty_states(command_center_factory) -> None:
    center = command_center_factory(actions_enabled=False, artifacts="empty")
    for screen, _title in SCREENS:
        center.goto_screen(screen)
        assert center.workspace_text().strip()
        center.diagnostics.assert_clean(center.page)
    center.goto_screen("research")
    assert "Research Candidates" in center.workspace_text()
    center.goto_screen("earnings")
    earnings = center.workspace_text()
    assert "Earnings Analysis" in earnings
    assert "No setup candidates" in earnings or "No eligible setup candidates" in earnings
    center.goto_screen("portfolio")
    assert "Portfolio" in center.workspace_text()
    center.goto_screen("sandbox")
    assert "No preview run yet" in center.workspace_text()


def test_realistic_artifacts_render_research_earnings_and_portfolio(command_center_factory) -> None:
    center = command_center_factory(artifacts="realistic")
    center.goto_screen("research")
    research = center.workspace_text()
    assert "MSFT" in research
    assert "AAPL" in research

    center.goto_screen("earnings")
    date_value = center.page.locator("#earningsDate").input_value()
    assert date_value, "Earnings date picker should show the artifact ISO date"
    earnings = center.workspace_text()
    assert "AAPL" in earnings
    assert "Apple Inc." in earnings

    center.goto_screen("portfolio")
    assert "MSFT" in center.workspace_text()
    center.diagnostics.assert_clean(center.page)


def test_research_ui_copy_does_not_leak_banned_trade_instructions(command_center: CommandCenter) -> None:
    command_center.goto_screen("research")
    text = command_center.workspace_text()
    assert scan_dashboard_ui_copy(text) == []
    assert "Sandbox Eligible" not in text
    assert "Pullback buy zone" not in text
    assert "Research Setup Ready" in text
