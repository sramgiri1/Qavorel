from __future__ import annotations

import json
from typing import Any

from projects.alphahunter.dashboard.tests.ui.conftest import CommandCenter
from projects.alphahunter.dashboard.tests.ui.helpers import SESSION_TOKEN


AUTH_URL = "https://us.etrade.com/e/t/etws/authorize?key=demo-key&token=req-token"
FLOW_ID = "etrade-sandbox-ui-flow"


class _ActionResult:
    def __init__(self, payload: dict[str, Any]) -> None:
        self._payload = payload

    def to_dict(self) -> dict[str, Any]:
        return dict(self._payload)


def _mock_etrade_runner(request: Any, config: Any = None) -> _ActionResult:
    action = request.action_type
    environment = str((request.payload or {}).get("environment") or "sandbox")
    if action == "etrade_start_manual_oauth_login":
        return _ActionResult(
            {
                "status": "completed",
                "message": "OAuth login URL ready.",
                "data": {
                    "environment": environment,
                    "flow_id": FLOW_ID,
                    "authorization_url": AUTH_URL,
                    "authorization_url_redacted": "https://us.etrade.com/e/t/etws/authorize?key=%2A%2A%2A&token=%2A%2A%2A",
                    "repair_state": "waiting_for_verifier",
                    "status": "login_url_ready",
                    "message": "Waiting for verifier / PIN.",
                },
            }
        )
    if action == "etrade_submit_oauth_verifier":
        return _ActionResult(
            {
                "status": "completed",
                "message": "E*TRADE connection completed.",
                "data": {
                    "environment": environment,
                    "repair_state": "healthy",
                    "status": "connected",
                    "message": "Sandbox E*TRADE is connected.",
                },
            }
        )
    if action == "etrade_test_quote":
        return _ActionResult(
            {
                "status": "completed",
                "message": "Quote smoke test passed.",
                "data": {"environment": environment, "status": "succeeded", "message": "SPY quote passed."},
            }
        )
    return _ActionResult({"status": "failed", "message": f"Unexpected action {action}", "data": {}, "errors": [action]})


def test_etrade_connection_cards_and_oauth_flow(command_center: CommandCenter, monkeypatch) -> None:
    page = command_center.page
    monkeypatch.setattr("projects.alphahunter.dashboard.dashboard_server.run_dashboard_action", _mock_etrade_runner)
    page.context.route("https://us.etrade.com/**", lambda route: route.fulfill(status=200, body="mocked etrade login", content_type="text/plain"))

    command_center.goto_screen("providers")
    card = page.locator('[data-etrade-card="sandbox"]')
    assert card.locator("h4").inner_text() == "Sandbox E*TRADE"
    assert "Needs Login" in card.inner_text()
    complete = card.locator(".etrade-complete-btn")
    assert complete.is_disabled()

    with page.expect_popup() as popup_info:
        card.locator('[data-action-type="etrade_start_manual_oauth_login"]').first.click()
    popup = popup_info.value
    popup.wait_for_load_state("domcontentloaded")
    assert "req-token" not in page.content()
    assert AUTH_URL not in page.content()
    assert "authorization_url" not in page.content()

    flow = page.locator('[data-oauth-flow="sandbox"]')
    flow.wait_for(state="visible")
    assert "Waiting for verifier" in page.locator('[data-oauth-msg="sandbox"]').inner_text()
    assert complete.is_enabled()
    page.fill('.etrade-verifier-input[data-env="sandbox"]', "98C2W")
    complete.click()
    page.wait_for_selector("#toast.show")
    assert "98C2W" not in page.locator("#qavorel-dashboard-data").inner_text()
    command_center.diagnostics.assert_clean(page)


def test_etrade_oauth_http_response_redacts_authorization_url(command_center: CommandCenter, monkeypatch) -> None:
    monkeypatch.setattr("projects.alphahunter.dashboard.dashboard_server.run_dashboard_action", _mock_etrade_runner)
    response = command_center.page.request.post(
        f"{command_center.origin}/api/actions",
        data=json.dumps({"token": SESSION_TOKEN, "action_type": "etrade_start_manual_oauth_login", "payload": {"environment": "sandbox"}}),
        headers={"Content-Type": "application/json"},
    )
    assert response.ok
    payload = response.json()
    dumped = json.dumps(payload)
    assert "authorization_url" not in payload.get("data", {})
    assert "req-token" not in dumped
    assert payload["data"]["oauth_redirect_path"].startswith("/api/etrade/oauth-redirect?flow_id=")
    redirect = command_center.page.request.get(
        f"{command_center.origin}{payload['data']['oauth_redirect_path']}",
        max_redirects=0,
    )
    assert redirect.status in {301, 302, 303, 307, 308}
    command_center.page.context.route("https://us.etrade.com/**", lambda route: route.fulfill(status=200, body="ok"))


def test_etrade_quote_action_from_connection_card(command_center: CommandCenter, monkeypatch) -> None:
    monkeypatch.setattr("projects.alphahunter.dashboard.dashboard_server.run_dashboard_action", _mock_etrade_runner)
    command_center.goto_screen("providers")
    command_center.page.locator('[data-etrade-card="sandbox"] [data-action-type="etrade_test_quote"]').click()
    command_center.page.wait_for_selector("#toast.show")
    assert "authorization_url" not in command_center.page.content()
