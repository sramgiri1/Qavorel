import json
from pathlib import Path

import pytest

from projects.alphahunter.broker.broker_errors import BrokerSafetyError
from projects.alphahunter.broker.etrade import etrade_accounts, etrade_sandbox
from projects.alphahunter.broker.etrade.etrade_account_normalizer import normalize_accounts_response
from projects.alphahunter.broker.etrade.etrade_account_selection import resolve_account_id_key, write_account_selection
from projects.alphahunter.broker.etrade.etrade_types import ETradeOrderTicket, ETradeResponse


def _sample_json_payload():
    return {
        "AccountListResponse": {
            "Accounts": {
                "Account": [
                    {
                        "accountId": "123456789",
                        "accountIdKey": "REAL_ACCOUNT_KEY_123",
                        "accountMode": "CASH",
                        "accountType": "INDIVIDUAL",
                        "accountName": "Primary",
                        "accountStatus": "ACTIVE",
                    }
                ]
            }
        }
    }


def test_json_account_response_parses_account_id_key():
    normalized = normalize_accounts_response(_sample_json_payload(), environment="sandbox")
    assert normalized["account_id_key_count"] == 1
    assert normalized["accounts"][0]["account_id_key"] == "REAL_ACCOUNT_KEY_123"
    assert normalized["accounts"][0]["account_id"] == "123456789"


def test_xml_account_response_parses_account_id_key():
    xml = """
    <AccountListResponse>
      <Accounts>
        <Account>
          <accountId>987654321</accountId>
          <accountIdKey>XML_ACCOUNT_KEY_456</accountIdKey>
          <accountMode>CASH</accountMode>
          <accountType>INDIVIDUAL</accountType>
        </Account>
      </Accounts>
    </AccountListResponse>
    """
    normalized = normalize_accounts_response(xml, environment="sandbox", response_format="xml")
    assert normalized["response_format"] == "xml"
    assert normalized["account_id_key_count"] == 1
    assert normalized["accounts"][0]["account_id_key"] == "XML_ACCOUNT_KEY_456"


def test_secure_normalized_save_keeps_key_and_redacted_reports_mask_it(tmp_path, monkeypatch):
    monkeypatch.setattr(etrade_accounts, "ACCOUNTS_OUT", tmp_path)
    monkeypatch.setattr(etrade_accounts, "AUTH_OUT", tmp_path / "auth")
    monkeypatch.setattr(etrade_accounts, "RAW_JSON", tmp_path / "latest_accounts_raw.secure.json")
    monkeypatch.setattr(etrade_accounts, "RAW_XML", tmp_path / "latest_accounts_raw.secure.xml")
    monkeypatch.setattr(etrade_accounts, "NORMALIZED_SECURE", tmp_path / "latest_accounts_normalized.secure.json")
    monkeypatch.setattr(etrade_accounts, "REDACTED_JSON", tmp_path / "latest_accounts.redacted.json")
    monkeypatch.setattr(etrade_accounts, "REDACTED_HTML", tmp_path / "latest_accounts.html")
    monkeypatch.setattr(etrade_accounts, "COMPAT_JSON", tmp_path / "compat_latest_accounts.json")
    monkeypatch.setattr(etrade_accounts, "COMPAT_HTML", tmp_path / "compat_latest_accounts.html")
    monkeypatch.setattr(etrade_accounts, "DIAGNOSTICS_JSON", tmp_path / "account_discovery_diagnostics.json")
    monkeypatch.setattr(etrade_accounts, "DIAGNOSTICS_HTML", tmp_path / "account_discovery_diagnostics.html")
    normalized = normalize_accounts_response(_sample_json_payload(), environment="sandbox")
    redacted = etrade_accounts.build_redacted_accounts_report(normalized, status="succeeded", message="Accounts loaded.")
    etrade_accounts.write_accounts_outputs(
        raw_text=json.dumps(_sample_json_payload()),
        raw_data=_sample_json_payload(),
        response_format="json",
        normalized=normalized,
        redacted_display=redacted,
        diagnostics=etrade_accounts.build_account_diagnostics({"generated_at": "now", "environment": "sandbox", "warnings": [], "errors": []}, normalized=normalized, response_format="json"),
        save_raw=True,
        save_secure=True,
    )
    secure_text = (tmp_path / "latest_accounts_normalized.secure.json").read_text()
    redacted_text = (tmp_path / "latest_accounts.redacted.json").read_text()
    html_text = (tmp_path / "latest_accounts.html").read_text()
    compat_text = (tmp_path / "compat_latest_accounts.json").read_text()
    assert "REAL_ACCOUNT_KEY_123" in secure_text
    assert "REAL_ACCOUNT_KEY_123" not in redacted_text
    assert "REAL_ACCOUNT_KEY_123" not in html_text
    assert "Redacted display file only" in compat_text


def test_discover_account_selection_writes_secure_payload(monkeypatch):
    normalized = normalize_accounts_response(_sample_json_payload(), environment="sandbox")
    written = {}

    def fake_write(account, *, environment, source):
        written.update({"account": account, "environment": environment, "source": source})

    monkeypatch.setattr(etrade_accounts, "write_account_selection", fake_write)
    result = etrade_accounts.discover_account_selection(normalized, environment="sandbox")
    assert result["status"] == "succeeded"
    assert result["account_id_key_present"] is True
    assert written["account"]["account_id_key"] == "REAL_ACCOUNT_KEY_123"


def test_multiple_accounts_require_select_account_index():
    payload = {
        "AccountListResponse": {
            "Accounts": {
                "Account": [
                    {"accountId": "1", "accountIdKey": "KEY1"},
                    {"accountId": "2", "accountIdKey": "KEY2"},
                ]
            }
        }
    }
    normalized = normalize_accounts_response(payload, environment="sandbox")
    result = etrade_accounts.discover_account_selection(normalized, environment="sandbox")
    assert result["status"] == "multiple_accounts_require_selection"


def test_account_id_key_resolution_order(monkeypatch, tmp_path):
    selection = tmp_path / "selection.json"
    selection.write_text(json.dumps({"environment": "sandbox", "account_id_key": "SELECTION_KEY"}))
    monkeypatch.delenv("QAVOREL_ETRADE_ACCOUNT_ID_KEY", raising=False)
    monkeypatch.delenv("ALPHAHUNTER_ETRADE_ACCOUNT_ID_KEY", raising=False)
    assert resolve_account_id_key(environment="sandbox", selection_path=selection) == "SELECTION_KEY"
    monkeypatch.setenv("ALPHAHUNTER_ETRADE_ACCOUNT_ID_KEY", "LEGACY_KEY")
    assert resolve_account_id_key(environment="sandbox", selection_path=selection) == "LEGACY_KEY"
    monkeypatch.setenv("QAVOREL_ETRADE_ACCOUNT_ID_KEY", "QAVOREL_KEY")
    assert resolve_account_id_key(environment="sandbox", selection_path=selection) == "QAVOREL_KEY"


def test_production_account_id_key_uses_production_specific_env(monkeypatch, tmp_path):
    selection = tmp_path / "production_selection.json"
    selection.write_text(json.dumps({"environment": "production", "account_id_key": "PROD_SELECTION_KEY"}))
    monkeypatch.setenv("QAVOREL_ETRADE_ACCOUNT_ID_KEY", "SANDBOX_OR_GENERIC_KEY")
    monkeypatch.delenv("QAVOREL_ETRADE_PRODUCTION_ACCOUNT_ID_KEY", raising=False)

    assert resolve_account_id_key(environment="production", selection_path=selection) == "PROD_SELECTION_KEY"

    monkeypatch.setenv("QAVOREL_ETRADE_PRODUCTION_ACCOUNT_ID_KEY", "PROD_ENV_KEY")
    assert resolve_account_id_key(environment="production", selection_path=selection) == "PROD_ENV_KEY"


def test_write_production_account_selection_uses_production_paths(monkeypatch, tmp_path):
    monkeypatch.setattr("projects.alphahunter.broker.etrade.etrade_account_selection.PRODUCTION_ACCOUNT_SELECTION_SECURE_PATH", tmp_path / "latest_production_account_selection.secure.json")
    monkeypatch.setattr("projects.alphahunter.broker.etrade.etrade_account_selection.PRODUCTION_ACCOUNT_SELECTION_HTML_PATH", tmp_path / "latest_production_account_selection.html")

    paths = write_account_selection({"account_id": "123456", "account_id_key": "PROD_KEY", "account_index": 0}, environment="production")

    assert paths["selection_secure_json"].endswith("latest_production_account_selection.secure.json")
    assert (tmp_path / "latest_production_account_selection.secure.json").exists()
    assert (tmp_path / "latest_production_account_selection.html").exists()


def test_missing_account_id_key_blocks_sandbox_before_http(monkeypatch):
    calls = []

    class CountingClient:
        def request(self, method, path, **kwargs):
            calls.append(path)
            return ETradeResponse(status_code=200, data={})

    monkeypatch.setenv("ALPHAHUNTER_ETRADE_CONSUMER_KEY", "key")
    monkeypatch.setenv("ALPHAHUNTER_ETRADE_CONSUMER_SECRET", "secret")
    monkeypatch.setattr(etrade_sandbox, "resolve_account_id_key", lambda **kwargs: (_ for _ in ()).throw(BrokerSafetyError("Missing E*TRADE accountIdKey.")))
    result = etrade_sandbox.validate_order_lifecycle(
        client=CountingClient(),
        ticket=ETradeOrderTicket(symbol="AAPL", quantity=1, limit_price=1.0),
        confirm_sandbox_place=True,
    )
    assert result["status"] == "failed"
    assert calls == []
