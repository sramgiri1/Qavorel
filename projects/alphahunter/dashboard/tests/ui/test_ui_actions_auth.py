from __future__ import annotations

import json

from projects.alphahunter.dashboard.tests.ui.conftest import CommandCenter
from projects.alphahunter.dashboard.tests.ui.helpers import SESSION_TOKEN


def test_session_token_is_not_embedded_in_html_json_or_dom(command_center: CommandCenter) -> None:
    html = command_center.html_path.read_text(encoding="utf-8")
    data = command_center.data_path.read_text(encoding="utf-8")
    rendered = command_center.page.content()
    assert SESSION_TOKEN not in html
    assert SESSION_TOKEN not in data
    assert SESSION_TOKEN not in rendered
    assert command_center.data.get("dashboard_action_token") in {"", None}
    storage = command_center.page.evaluate("() => JSON.stringify({local: {...localStorage}, session: {...sessionStorage}})")
    assert SESSION_TOKEN not in storage


def test_session_bootstrap_returns_token_only_when_actions_enabled(command_center: CommandCenter, monitor_center: CommandCenter) -> None:
    enabled = command_center.page.request.get(f"{command_center.origin}/api/actions/session")
    assert enabled.ok
    payload = enabled.json()
    assert payload["token"] == SESSION_TOKEN

    disabled = monitor_center.page.request.get(f"{monitor_center.origin}/api/actions/session")
    assert disabled.status == 403
    assert SESSION_TOKEN not in disabled.text()


def test_action_post_and_status_require_bearer_token(command_center: CommandCenter) -> None:
    page = command_center.page
    unauth = page.request.post(
        f"{command_center.origin}/api/actions",
        data=json.dumps({"action_type": "refresh_home_data", "payload": {}}),
        headers={"Content-Type": "application/json"},
    )
    assert unauth.status == 403

    missing_status = page.request.get(f"{command_center.origin}/api/actions/latest/status")
    assert missing_status.status == 403

    bad_status = page.request.get(
        f"{command_center.origin}/api/actions/latest/status",
        headers={"Authorization": "Bearer wrong-token"},
    )
    assert bad_status.status == 403

    queued = page.request.post(
        f"{command_center.origin}/api/actions",
        data=json.dumps({"token": SESSION_TOKEN, "action_type": "refresh_home_data", "payload": {"provider_mode": "live"}}),
        headers={"Content-Type": "application/json"},
    )
    assert queued.status == 202
    action_id = queued.json()["action_id"]
    status = page.request.get(
        f"{command_center.origin}/api/actions/{action_id}/status",
        headers={"Authorization": f"Bearer {SESSION_TOKEN}"},
    )
    assert status.ok
    body = status.json()
    assert body["action_id"] == action_id
    assert SESSION_TOKEN not in status.text()


def test_monitor_mode_rejects_mutating_posts(monitor_center: CommandCenter) -> None:
    response = monitor_center.page.request.post(
        f"{monitor_center.origin}/api/actions",
        data=json.dumps({"token": SESSION_TOKEN, "action_type": "refresh_home_data", "payload": {}}),
        headers={"Content-Type": "application/json"},
    )
    assert response.status == 405


def test_refresh_home_data_from_ui_uses_session_token(command_center: CommandCenter) -> None:
    page = command_center.page
    with page.expect_request(lambda request: request.url.endswith("/api/actions") and request.method == "POST") as pending:
        page.locator('[data-action-type="refresh_home_data"]').first.click()
    request = pending.value
    payload = request.post_data_json
    assert payload["token"] == SESSION_TOKEN
    assert payload["action_type"] == "refresh_home_data"
    page.wait_for_selector("#toast.show")
    assert SESSION_TOKEN not in page.content()
