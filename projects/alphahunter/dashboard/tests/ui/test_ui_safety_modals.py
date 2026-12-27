from __future__ import annotations

from projects.alphahunter.dashboard.tests.ui.conftest import CommandCenter


def test_place_from_preview_stays_disabled_when_bridge_unsupported(command_center: CommandCenter) -> None:
    page = command_center.page
    command_center.goto_screen("sandbox")
    buy_place = page.locator("#sbPlaceBtn")
    sell_place = page.locator("#sellPlaceBtn")
    assert buy_place.is_disabled()
    assert sell_place.is_disabled()
    assert "dashboard bridge is supported" in (buy_place.get_attribute("title") or "")
    assert command_center.data["sandbox"]["buyPlace"]["placeBridgeAvailable"] is False
    assert command_center.data["sandbox"]["sellPlace"]["placeBridgeAvailable"] is False
    buy_place.click(force=True)
    assert page.locator("#modalOverlay").evaluate("el => !el.classList.contains('open')")


def test_confirmation_phrases_match_dashboard_state_and_server_contract(command_center: CommandCenter) -> None:
    page = command_center.page
    buy_phrase = command_center.data["sandbox"]["buyPlace"]["confirmationPhrase"]
    sell_phrase = command_center.data["sandbox"]["sellPlace"]["confirmationPhrase"]
    assert buy_phrase.startswith("PLACE SANDBOX ")
    assert sell_phrase.startswith("SELL SANDBOX ")

    page.evaluate("() => window.openModal('sandboxPlace')")
    assert page.locator("#sandboxPlacePhrase").inner_text() == buy_phrase
    assert page.locator("#doSandboxPlace").is_disabled()
    page.fill("#confirmSandboxPlace", "PLACE SANDBOX 10 ORDERS")
    if buy_phrase != "PLACE SANDBOX 10 ORDERS":
        assert page.locator("#doSandboxPlace").is_disabled()
    page.fill("#confirmSandboxPlace", buy_phrase)
    assert page.locator("#doSandboxPlace").is_enabled()
    page.locator('[data-modal="sandboxPlace"] [data-close]').click()

    page.evaluate("() => window.openModal('sandboxSell')")
    assert page.locator("#sandboxSellPhrase").inner_text() == sell_phrase
    page.fill("#confirmSandboxSell", sell_phrase)
    assert page.locator("#doSandboxSell").is_enabled()
    page.keyboard.press("Escape")
    assert page.locator("#modalOverlay").evaluate("el => !el.classList.contains('open')")


def test_production_preview_confirmation_phrase_matches_server(command_center: CommandCenter) -> None:
    page = command_center.page
    command_center.goto_screen("live")
    page.locator("#liveProdPreviewBtn").click()
    page.wait_for_selector('[data-modal="prodPreview"]', state="visible")
    assert page.locator('[data-modal="prodPreview"] .confirm-phrase').inner_text() == "PREVIEW PRODUCTION 1 ORDER"
    assert page.locator("#doProdPreview").is_disabled()
    page.fill("#confirmProdPreview", "PREVIEW PRODUCTION")
    assert page.locator("#doProdPreview").is_disabled()
    page.fill("#confirmProdPreview", "PREVIEW PRODUCTION 1 ORDER")
    assert page.locator("#doProdPreview").is_enabled()
    page.locator('[data-modal="prodPreview"] [data-close]').click()


def test_live_trading_lock_indicators_and_modal(command_center: CommandCenter) -> None:
    page = command_center.page
    command_center.goto_screen("live")
    text = command_center.workspace_text()
    assert "Live trading is locked in this build" in text
    assert page.locator(".nav-item[data-screen='live'] .nav-badge.lock").inner_text() == "Locked"
    locked = page.locator("[data-locked]")
    assert locked.count() == 2
    locked.first.click()
    page.wait_for_selector('[data-modal="liveLocked"]', state="visible")
    assert "Live trading is locked" in page.locator('[data-modal="liveLocked"]').inner_text()
    page.locator('[data-modal="liveLocked"] [data-close]').click()
    command_center.goto_screen("home")
    assert "Live Locked" in command_center.workspace_text()
    command_center.goto_screen("providers")
    assert "Locked" in command_center.workspace_text()
