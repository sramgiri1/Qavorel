from __future__ import annotations

from projects.alphahunter.dashboard.tests.ui.conftest import CommandCenter
from projects.alphahunter.dashboard.tests.ui.helpers import SCREENS


ASSET_PATHS = [
    "/dashboard/latest_dashboard.css",
    "/dashboard/latest_dashboard.js",
    "/dashboard/vendor/ag-grid/ag-grid-community.min.js",
    "/dashboard/vendor/ag-grid/ag-grid.css",
    "/dashboard/vendor/ag-grid/ag-theme-quartz.css",
]


def test_command_center_loads_without_browser_errors(command_center: CommandCenter) -> None:
    page = command_center.page
    assert page.title() == "Qavorel Dashboard"
    assert page.locator("#workspace .screen.active").get_attribute("data-screen-label") == "home"
    assert "market command center" in command_center.workspace_text().lower()
    command_center.diagnostics.assert_clean(page)


def test_csp_header_and_vendored_assets_are_served(command_center: CommandCenter) -> None:
    page = command_center.page
    response = page.request.get(command_center.url)
    csp = response.headers.get("content-security-policy") or ""
    assert "default-src 'self'" in csp
    assert "script-src 'self'" in csp
    html = command_center.html_path.read_text(encoding="utf-8")
    assert "cdn.jsdelivr.net" not in html
    assert "vendor/ag-grid/ag-grid-community.min.js" in html
    for path in ASSET_PATHS:
        asset = page.request.get(f"{command_center.origin}{path}")
        assert asset.ok, f"{path} returned {asset.status}"
        assert asset.body(), f"{path} was empty"
    command_center.diagnostics.assert_clean(page)


def test_all_screens_render_without_page_errors(command_center: CommandCenter) -> None:
    page = command_center.page
    for screen, title in SCREENS:
        command_center.goto_screen(screen)
        assert page.locator("#topTitle").inner_text() == title
        assert command_center.workspace_text().strip()
        command_center.diagnostics.assert_clean(page)


def test_hash_navigation_opens_research(command_center: CommandCenter) -> None:
    page = command_center.page
    page.goto(f"{command_center.url}#research", wait_until="networkidle")
    page.reload(wait_until="networkidle")
    page.wait_for_selector('.screen.active[data-screen-label="research"]')
    assert "Research Candidates" in command_center.workspace_text()
    command_center.diagnostics.assert_clean(page)
