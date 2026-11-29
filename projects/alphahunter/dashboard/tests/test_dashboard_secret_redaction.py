from __future__ import annotations

import json

from projects.alphahunter.dashboard.dashboard_etrade_connection import safe_action_data


def test_oauth_action_status_removes_private_authorization_url() -> None:
    result = {
        "status": "login_url_ready",
        "authorization_url": "https://us.etrade.com/e/t/etws/authorize?key=consumer&token=requesttoken",
        "authorization_url_redacted": "https://us.etrade.com/e/t/etws/authorize?key=%2A%2A%2A&token=%2A%2A%2A",
        "oauth_token": "requesttoken",
        "oauth_token_secret": "secret",
        "verifier_code": "98C2W",
        "accountIdKey": "full-account-key",
        "account_id": "123456789",
    }

    safe = safe_action_data(result)
    text = json.dumps(safe)

    assert "authorization_url" not in safe
    assert "requesttoken" not in text
    assert '"secret"' not in text
    assert "98C2W" not in text
    assert "full-account-key" not in text
    assert "123456789" not in text


def test_redaction_preserves_public_status_fields() -> None:
    safe = safe_action_data(
        {
            "status": "connected",
            "environment": "sandbox",
            "token_status": "active",
            "token_present": True,
            "account_status": "selected",
            "live_orders_placed": 0,
        }
    )

    assert safe["status"] == "connected"
    assert safe["environment"] == "sandbox"
    assert safe["token_status"] == "active"
    assert safe["token_present"] is True
    assert safe["live_orders_placed"] == 0
