from __future__ import annotations

import json
from pathlib import Path

from projects.alphahunter.broker.etrade.etrade_types import ETradeResponse
from projects.alphahunter.dashboard import dashboard_etrade_connection as dec


class FakeClient:
    calls: list[tuple[str, str]] = []

    def __init__(self, config, token=None):  # noqa: ANN001
        self.config = config
        self.token = token

    def request(self, method: str, path: str, **kwargs):  # noqa: ANN003
        self.calls.append((method, path))
        if "request_token" in path:
            return ETradeResponse(status_code=200, text="oauth_token=reqtoken123&oauth_token_secret=reqsecret456")
        if "access_token" in path:
            return ETradeResponse(status_code=200, text="oauth_token=acctoken123&oauth_token_secret=accsecret456")
        if "renew" in path:
            return ETradeResponse(status_code=200, text="")
        return ETradeResponse(status_code=200, text="")


def _patch_paths(monkeypatch, tmp_path: Path) -> None:
    broker_dir = tmp_path / "broker"
    monkeypatch.setattr(dec, "BROKER_DASHBOARD_DIR", broker_dir)
    for name in [
        "BROKER_STATE_JSON",
        "BROKER_STATE_HTML",
        "OAUTH_FLOW_JSON",
        "OAUTH_FLOW_HTML",
        "OAUTH_FLOW_SECURE_JSON",
        "OAUTH_AUDIT_JSON",
        "OAUTH_AUDIT_HTML",
        "SMOKE_TEST_JSON",
        "SMOKE_TEST_HTML",
        "ACCOUNT_SELECTION_JSON",
        "ACCOUNT_SELECTION_HTML",
        "ACCOUNT_SELECTION_SECURE_JSON",
    ]:
        suffix = getattr(dec, name).name
        monkeypatch.setattr(dec, name, broker_dir / suffix)


def test_start_manual_oauth_login_returns_new_tab_url_and_redacts_artifact(monkeypatch, tmp_path: Path) -> None:
    _patch_paths(monkeypatch, tmp_path)
    monkeypatch.setattr(dec, "credentials_from_env", lambda env: {"consumer_key": "ckey", "consumer_secret": "csecret", "account_id_key": None})
    monkeypatch.setattr(dec, "ETradeHttpClient", FakeClient)

    result = dec.start_manual_oauth_login(environment="sandbox")

    assert result["status"] == "login_url_ready"
    assert result["repair_state"] == "waiting_for_verifier"
    assert "authorization_url" in result
    assert "reqtoken123" in result["authorization_url"]
    secure = json.loads(dec.OAUTH_FLOW_SECURE_JSON.read_text(encoding="utf-8"))
    assert secure["request_token_secret"] == "reqsecret456"
    public = dec.OAUTH_FLOW_JSON.read_text(encoding="utf-8")
    assert "reqsecret456" not in public
    assert "reqtoken123" not in public


def test_submit_verifier_exchanges_token_without_writing_verifier(monkeypatch, tmp_path: Path) -> None:
    _patch_paths(monkeypatch, tmp_path)
    saved: dict[str, str] = {}
    monkeypatch.setattr(dec, "credentials_from_env", lambda env: {"consumer_key": "ckey", "consumer_secret": "csecret", "account_id_key": None})
    monkeypatch.setattr(dec, "ETradeHttpClient", FakeClient)
    monkeypatch.setattr(dec, "save_token", lambda token, **kwargs: saved.update(token.to_dict()) or tmp_path / "token.secure.json")
    monkeypatch.setattr(dec, "list_accounts_for_dashboard", lambda environment: {"repair_state": "connected", "accounts": []})
    monkeypatch.setattr(dec, "run_smoke_test", lambda environment, symbol="SPY": {"status": "succeeded", "quote_status": "passed", "account_status": "passed", "account_selected": True, "environment": environment, "provider": "etrade"})
    start = dec.start_manual_oauth_login(environment="sandbox")

    result = dec.submit_oauth_verifier(environment="sandbox", flow_id=start["flow_id"], verifier_code="98C2W")

    assert result["status"] == "connected"
    assert saved["token"] == "acctoken123"
    assert saved["token_secret"] == "accsecret456"
    assert saved["token_type"] == "access_token"
    assert "98C2W" not in dec.OAUTH_FLOW_JSON.read_text(encoding="utf-8")
    assert "accsecret456" not in dec.OAUTH_FLOW_JSON.read_text(encoding="utf-8")


def test_expired_login_flow_cannot_submit_verifier(monkeypatch, tmp_path: Path) -> None:
    _patch_paths(monkeypatch, tmp_path)
    dec.OAUTH_FLOW_SECURE_JSON.parent.mkdir(parents=True, exist_ok=True)
    dec.OAUTH_FLOW_SECURE_JSON.write_text(
        json.dumps(
            {
                "flow_id": "expired-flow",
                "environment": "sandbox",
                "request_token": "tok",
                "request_token_secret": "sec",
                "started_at": "2026-06-01T00:00:00Z",
                "expires_at": "2026-06-01T00:01:00Z",
                "status": "waiting_for_verifier",
            }
        ),
        encoding="utf-8",
    )

    result = dec.submit_oauth_verifier(environment="sandbox", flow_id="expired-flow", verifier_code="98C2W")

    assert result["status"] == "failed"
    assert "expired" in result["message"].lower()


def test_account_display_masks_sensitive_identifiers() -> None:
    row = dec._display_account(  # noqa: SLF001
        {"account_index": 0, "account_id": "123456789", "account_id_key": "test-only-key-7890", "account_type": "MARGIN", "account_name": "Main"},
        "sandbox",
    )

    assert row["masked_account_id"] == "****6789"
    assert row["account_id_key_preview"] == "****7890"
    assert "test-only-key-7890" not in json.dumps(row)


def test_fix_connection_renews_when_same_day_token_smoke_fails(monkeypatch, tmp_path: Path) -> None:
    _patch_paths(monkeypatch, tmp_path)
    renewed = {"called": False}
    monkeypatch.setattr(dec, "connection_card", lambda env: {"repair_state": "healthy", "token_status": "active"})
    monkeypatch.setattr(dec, "run_smoke_test", lambda environment, symbol="SPY": {"status": "failed", "quote_status": "failed"})

    def fake_renew(environment: str) -> dict[str, str]:
        renewed["called"] = True
        return {"status": "connected", "repair_state": "connected", "message": "renewed"}

    monkeypatch.setattr(dec, "renew_token", fake_renew)

    result = dec.fix_connection(environment="sandbox")

    assert renewed["called"] is True
    assert result["status"] == "connected"
