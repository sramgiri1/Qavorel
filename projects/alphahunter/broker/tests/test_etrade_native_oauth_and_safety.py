import base64
import hashlib
import hmac
import json
from pathlib import Path

import pytest

from projects.alphahunter.broker.broker_audit import write_audit_event
from projects.alphahunter.broker.broker_errors import BrokerOrderError, BrokerSafetyError
from projects.alphahunter.broker.broker_redaction import redact
from projects.alphahunter.broker.etrade.etrade_config import DEFAULT_ETRADE_CONFIG, load_etrade_config
from projects.alphahunter.broker.etrade.etrade_oauth import (
    build_authorization_header,
    percent_encode,
    sign_hmac_sha1,
    signature_base_string,
)
from projects.alphahunter.broker.etrade.etrade_order_payloads import (
    assert_preview_matches,
    build_equity_limit_order_payload,
    order_fingerprint,
)
from projects.alphahunter.broker.etrade.etrade_orders import place_order
from projects.alphahunter.broker.etrade.etrade_sandbox import validate_order_lifecycle
from projects.alphahunter.broker.etrade.etrade_types import ETradeOrderTicket, ETradeResponse


def test_no_pyetrade_dependency_or_imports():
    requirement_files = list(Path(".").glob("requirements*.txt")) + list(Path(".").glob("**/requirements*.txt"))
    for path in requirement_files:
        assert "pyetrade" not in path.read_text(encoding="utf-8", errors="ignore").lower()
    broker_sources = "\n".join(
        path.read_text(encoding="utf-8")
        for path in Path("projects/alphahunter/broker").rglob("*.py")
        if "/tests/" not in str(path)
    )
    assert "import pyetrade" not in broker_sources
    assert "from pyetrade" not in broker_sources


def test_oauth_signature_base_string_is_deterministic():
    base = signature_base_string(
        "GET",
        "https://apisb.etrade.com/oauth/request_token",
        {
            "oauth_consumer_key": "key",
            "oauth_nonce": "nonce",
            "oauth_signature_method": "HMAC-SHA1",
            "oauth_timestamp": "123",
            "oauth_version": "1.0",
            "oauth_callback": "oob",
        },
    )
    assert base == (
        "GET&https%3A%2F%2Fapisb.etrade.com%2Foauth%2Frequest_token&"
        "oauth_callback%3Doob%26oauth_consumer_key%3Dkey%26oauth_nonce%3Dnonce%26"
        "oauth_signature_method%3DHMAC-SHA1%26oauth_timestamp%3D123%26oauth_version%3D1.0"
    )
    expected = base64.b64encode(hmac.new(b"secret&token_secret", base.encode("utf-8"), hashlib.sha1).digest()).decode("ascii")
    assert sign_hmac_sha1(base, "secret", "token_secret") == expected
    assert percent_encode("a b!*") == "a%20b%21%2A"


def test_authorization_header_redacts_secrets_in_reports():
    header = build_authorization_header(
        "GET",
        "https://apisb.etrade.com/oauth/request_token",
        consumer_key="consumer",
        consumer_secret="secret",
        nonce="nonce",
        timestamp="123",
    )
    assert header.startswith("OAuth ")
    assert "oauth_signature" in header
    safe = redact({"consumer_secret": "secret", "access_token": "token", "account_id_key": "ABC123456"})
    assert safe["consumer_secret"] != "secret"
    assert safe["access_token"] != "token"
    assert safe["account_id_key"] == "***3456"
    safe_url = redact({"details": "https://api.etrade.com/accounts/E5Nd4LJBsEi_UyHm4Vio9g/orders/479"})
    assert "E5Nd4LJBsEi_UyHm4Vio9g" not in json.dumps(safe_url)
    assert "/accounts/***/orders/479" in safe_url["details"]


def test_safe_config_defaults_block_all_order_modes(monkeypatch):
    for name in (
        "ALPHAHUNTER_ETRADE_ENABLED",
        "QAVOREL_ETRADE_ENABLED",
        "ALPHAHUNTER_ETRADE_ENABLE_READ_ONLY",
        "QAVOREL_ETRADE_ENABLE_READ_ONLY",
        "ALPHAHUNTER_ETRADE_ENABLE_SANDBOX_PREVIEW",
        "QAVOREL_ETRADE_ENABLE_SANDBOX_PREVIEW",
        "ALPHAHUNTER_ETRADE_ENABLE_SANDBOX_PLACE",
        "QAVOREL_ETRADE_ENABLE_SANDBOX_PLACE",
        "ALPHAHUNTER_ETRADE_ENABLE_PRODUCTION_PREVIEW",
        "QAVOREL_ETRADE_ENABLE_PRODUCTION_PREVIEW",
        "ALPHAHUNTER_ETRADE_ENABLE_LIVE_PLACE",
        "QAVOREL_ETRADE_ENABLE_LIVE_PLACE",
    ):
        monkeypatch.delenv(name, raising=False)
    cfg = load_etrade_config()
    assert cfg["native_client"] is True
    assert cfg["external_wrapper_dependency_allowed"] is False
    assert cfg["enabled"] is False
    assert cfg["allow_read_only"] is False
    assert cfg["allow_sandbox_place"] is False
    assert cfg["allow_production_preview"] is False
    assert cfg["allow_live_place"] is False
    assert cfg["kill_switch_enabled"] is True
    assert cfg["allow_market_orders"] is False
    assert cfg["allow_options"] is False
    assert cfg["allow_short_selling"] is False


def test_order_payload_allows_only_equity_buy_limit():
    ticket = ETradeOrderTicket(symbol="AAPL", quantity=1, limit_price=185.25)
    payload = build_equity_limit_order_payload("acct-key", ticket, config=DEFAULT_ETRADE_CONFIG)
    assert payload["PreviewOrderRequest"]["Order"][0]["priceType"] == "LIMIT"
    assert payload["PreviewOrderRequest"]["Order"][0]["Instrument"][0]["Product"]["securityType"] == "EQ"
    with pytest.raises(BrokerOrderError):
        build_equity_limit_order_payload("acct-key", ETradeOrderTicket(symbol="AAPL", quantity=1, limit_price=185.25, price_type="MARKET"), config=DEFAULT_ETRADE_CONFIG)
    with pytest.raises(BrokerOrderError):
        build_equity_limit_order_payload("acct-key", ETradeOrderTicket(symbol="AAPL", quantity=1, limit_price=185.25, security_type="OPTN"), config=DEFAULT_ETRADE_CONFIG)
    with pytest.raises(BrokerOrderError):
        build_equity_limit_order_payload("acct-key", ETradeOrderTicket(symbol="AAPL", quantity=1, limit_price=185.25, order_action="SELL_SHORT"), config=DEFAULT_ETRADE_CONFIG)
    with pytest.raises(BrokerOrderError):
        build_equity_limit_order_payload("acct-key", ETradeOrderTicket(symbol="AAPL", quantity=1, limit_price=185.25, order_action="SELL"), config=DEFAULT_ETRADE_CONFIG)
    sell_payload = build_equity_limit_order_payload(
        "acct-key",
        ETradeOrderTicket(symbol="AAPL", quantity=1, limit_price=185.25, order_action="SELL"),
        config={**DEFAULT_ETRADE_CONFIG, "allow_sandbox_sell_to_close": True},
    )
    assert sell_payload["PreviewOrderRequest"]["Order"][0]["Instrument"][0]["orderAction"] == "SELL"


def test_live_place_requires_preview_match_and_kill_switch_blocks():
    ticket = ETradeOrderTicket(symbol="AAPL", quantity=1, limit_price=100)
    changed = ETradeOrderTicket(symbol="AAPL", quantity=2, limit_price=100)
    with pytest.raises(BrokerOrderError):
        assert_preview_matches(changed, order_fingerprint(ticket))
    with pytest.raises(BrokerSafetyError):
        place_order(object(), "acct", ticket, preview_id="123", preview_fingerprint=order_fingerprint(ticket), config=DEFAULT_ETRADE_CONFIG)


class FakeSandboxClient:
    def request(self, method, path, **kwargs):
        if path.endswith("/preview") or path.endswith("/preview.json"):
            return ETradeResponse(status_code=200, data={"PreviewIds": [{"previewId": "P1"}]})
        if path.endswith("/place") or path.endswith("/place.json"):
            return ETradeResponse(status_code=200, data={"PlaceOrderResponse": {"OrderIds": [{"orderId": "O1"}]}})
        if path.endswith("/cancel") or path.endswith("/cancel.json"):
            return ETradeResponse(status_code=200, data={"cancelled": True})
        return ETradeResponse(status_code=200, data={})


def test_sandbox_lifecycle_uses_sandbox_only_and_mocked_calls(monkeypatch):
    monkeypatch.setenv("ALPHAHUNTER_ETRADE_CONSUMER_KEY", "key")
    monkeypatch.setenv("ALPHAHUNTER_ETRADE_CONSUMER_SECRET", "secret")
    cfg = {
        **DEFAULT_ETRADE_CONFIG,
        "enabled": True,
        "environment": "sandbox",
        "allow_read_only": True,
        "allow_sandbox_preview": True,
        "allow_sandbox_place": True,
    }
    result = validate_order_lifecycle(client=FakeSandboxClient(), config_path=None)
    assert result["status"] in {"blocked", "failed"}  # default config remains safe
    from projects.alphahunter.broker.etrade import etrade_sandbox

    monkeypatch.setattr(etrade_sandbox, "load_etrade_config", lambda _: cfg)
    monkeypatch.setattr(etrade_sandbox, "resolve_account_id_key", lambda **kwargs: "acct-key")
    result = validate_order_lifecycle(client=FakeSandboxClient(), config_path=None, confirm_sandbox_place=True)
    assert result["status"] == "passed"
    assert result["environment"] == "sandbox"


def test_audit_logs_do_not_include_secrets(tmp_path):
    event = write_audit_event("broker_login", details={"access_token": "SECRET_TOKEN", "account_id_key": "ACCOUNT1234"}, output_dir=tmp_path)
    assert "SECRET_TOKEN" not in json.dumps(event)
    assert "ACCOUNT1234" not in json.dumps(event)
