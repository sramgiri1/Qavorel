from __future__ import annotations

from projects.alphahunter.dashboard.tests.ui.conftest import CommandCenter
from projects.alphahunter.dashboard.tests.ui.helpers import SCREENS


def _assert_no_horizontal_overflow(center: CommandCenter) -> None:
    overflow = center.page.evaluate(
        """() => ({
            scrollWidth: document.documentElement.scrollWidth,
            clientWidth: document.documentElement.clientWidth,
        })"""
    )
    assert overflow["scrollWidth"] <= overflow["clientWidth"] + 2, overflow


def test_desktop_layout_has_no_horizontal_overflow_or_stuck_overlays(command_center: CommandCenter) -> None:
    page = command_center.page
    for screen, _title in SCREENS:
        command_center.goto_screen(screen)
        _assert_no_horizontal_overflow(command_center)
        overlay_open = page.locator("#modalOverlay").evaluate("el => el.classList.contains('open')")
        assert overlay_open is False
        toast_visible = page.locator("#toast").evaluate("el => el.classList.contains('show')")
        assert toast_visible is False
    command_center.goto_screen("live")
    page.locator("[data-locked]").first.click()
    page.wait_for_selector("#modalOverlay.open")
    box = page.locator('[data-modal="liveLocked"]').bounding_box()
    assert box is not None
    assert box["width"] <= 1440
    page.keyboard.press("Escape")
    command_center.diagnostics.assert_clean(page)


def test_empty_and_realistic_desktops_do_not_overflow(command_center_factory) -> None:
    empty = command_center_factory(actions_enabled=False, artifacts="empty")
    for screen in ("home", "earnings", "research", "portfolio"):
        empty.goto_screen(screen)
        _assert_no_horizontal_overflow(empty)

    realistic = command_center_factory(artifacts="realistic")
    for screen in ("home", "earnings", "research", "portfolio"):
        realistic.goto_screen(screen)
        _assert_no_horizontal_overflow(realistic)
