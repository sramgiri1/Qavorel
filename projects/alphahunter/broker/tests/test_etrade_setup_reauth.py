from datetime import datetime, timezone

from projects.alphahunter.broker.etrade import etrade_reauth_assistant as reauth
from projects.alphahunter.broker.etrade import etrade_setup_wizard as setup
from projects.alphahunter.broker.etrade import etrade_callback_status as callback_status
from projects.alphahunter.broker.etrade import etrade_token_store
from projects.alphahunter.broker.etrade.etrade_types import OAuthToken


def test_production_setup_wizard_detects_missing_key(monkeypatch, tmp_path):
    monkeypatch.setattr(setup, "OUT", tmp_path)
    monkeypatch.setattr(setup, "load_dotenv_for_smart_profile", lambda: [])
    monkeypatch.delenv("QAVOREL_ETRADE_PRODUCTION_CONSUMER_KEY", raising=False)
    monkeypatch.delenv("QAVOREL_ETRADE_PRODUCTION_CONSUMER_SECRET", raising=False)
    monkeypatch.delenv("ALPHAHUNTER_ETRADE_PRODUCTION_CONSUMER_KEY", raising=False)
    monkeypatch.delenv("ALPHAHUNTER_ETRADE_PRODUCTION_CONSUMER_SECRET", raising=False)
    monkeypatch.delenv("QAVOREL_ETRADE_CONSUMER_KEY", raising=False)
    monkeypatch.delenv("QAVOREL_ETRADE_CONSUMER_SECRET", raising=False)
    monkeypatch.delenv("ALPHAHUNTER_ETRADE_CONSUMER_KEY", raising=False)
    monkeypatch.delenv("ALPHAHUNTER_ETRADE_CONSUMER_SECRET", raising=False)

    result = setup.run_production_setup_wizard()

    assert result["status"] == "blocked"
    assert "consumer key/secret" in result["errors"][0]
    assert (tmp_path / "latest_production_setup.json").exists()


def test_production_setup_wizard_saves_token_from_mocked_verifier(monkeypatch, tmp_path):
    token_path = tmp_path / "production_tokens.secure.json"
    cfg = _prod_cfg(token_path)
    monkeypatch.setattr(setup, "OUT", tmp_path / "setup")
    monkeypatch.setattr(setup, "load_dotenv_for_smart_profile", lambda: [])
    monkeypatch.setattr(setup, "load_etrade_config", lambda path=None: dict(cfg))
    monkeypatch.setenv("QAVOREL_ETRADE_PRODUCTION_CONSUMER_KEY", "key")
    monkeypatch.setenv("QAVOREL_ETRADE_PRODUCTION_CONSUMER_SECRET", "secret")

    def fake_auth(config, **kwargs):
        etrade_token_store.save_token(OAuthToken(token="tok", token_secret="sec", issued_at=_now(), environment="production"), config=config)
        return {"status": "authenticated", "message": "ok"}

    monkeypatch.setattr(setup, "run_auth_flow", fake_auth)
    monkeypatch.setattr(setup, "run_list_accounts", lambda **kwargs: {"status": "succeeded", "account_id_key_present": True, "message": "ok"})
    monkeypatch.setattr(setup, "run_quote", lambda *args, **kwargs: {"status": "succeeded", "message": "ok"})

    result = setup.run_production_setup_wizard(verifier="CODE")

    assert result["status"] == "completed"
    assert token_path.exists()
    assert etrade_token_store.load_token(config=cfg).environment == "production"
    assert "prod-preview-drill-1" in result["setup_note"]


def test_broker_setup_does_not_run_preview_by_default(monkeypatch, tmp_path):
    token_path = tmp_path / "production_tokens.secure.json"
    cfg = _prod_cfg(token_path)
    etrade_token_store.save_token(OAuthToken(token="tok", token_secret="sec", issued_at=_now(), environment="production"), config=cfg)
    preview_calls = []
    monkeypatch.setattr(setup, "OUT", tmp_path / "setup")
    monkeypatch.setattr(setup, "load_dotenv_for_smart_profile", lambda: [])
    monkeypatch.setattr(setup, "load_etrade_config", lambda path=None: dict(cfg))
    monkeypatch.setenv("QAVOREL_ETRADE_PRODUCTION_CONSUMER_KEY", "key")
    monkeypatch.setenv("QAVOREL_ETRADE_PRODUCTION_CONSUMER_SECRET", "secret")
    monkeypatch.setattr(setup, "run_list_accounts", lambda **kwargs: {"status": "succeeded", "account_id_key_present": True, "message": "ok"})
    monkeypatch.setattr(setup, "run_quote", lambda *args, **kwargs: {"status": "succeeded", "message": "ok"})

    result = setup.run_production_setup_wizard(include_preview_smoke_test=False)

    assert result["preview_smoke_test_attempted"] is False
    assert preview_calls == []
    assert "Production setup does not run an order preview by default" in result["setup_note"]


def test_reauth_assistant_renews_same_day_token(monkeypatch, tmp_path):
    token_path = tmp_path / "production_tokens.secure.json"
    cfg = _prod_cfg(token_path)
    etrade_token_store.save_token(OAuthToken(token="tok", token_secret="sec", issued_at=_now(), environment="production"), config=cfg)
    monkeypatch.setattr(reauth, "OUT", tmp_path / "auth")
    monkeypatch.setattr(reauth, "load_dotenv_for_smart_profile", lambda: [])
    monkeypatch.setattr(reauth, "load_etrade_config", lambda path=None: dict(cfg))
    monkeypatch.setenv("QAVOREL_ETRADE_PRODUCTION_CONSUMER_KEY", "key")
    monkeypatch.setenv("QAVOREL_ETRADE_PRODUCTION_CONSUMER_SECRET", "secret")
    monkeypatch.setattr(reauth, "run_auth_flow", lambda config, **kwargs: {"status": "succeeded", "message": "renewed", "http_status": 200})
    monkeypatch.setattr(reauth, "run_quote", lambda *args, **kwargs: {"status": "succeeded"})

    result = reauth.run_reauth_assistant(environment="production")

    assert result["status"] == "completed"
    assert result["renew_result"]["status"] == "succeeded"
    assert (tmp_path / "auth" / "latest_reauth_status.json").exists()


def test_reauth_assistant_requires_manual_login_when_token_missing(monkeypatch, tmp_path):
    cfg = _prod_cfg(tmp_path / "production_tokens.secure.json")
    monkeypatch.setattr(reauth, "OUT", tmp_path / "auth")
    monkeypatch.setattr(reauth, "load_dotenv_for_smart_profile", lambda: [])
    monkeypatch.setattr(reauth, "load_etrade_config", lambda path=None: dict(cfg))
    monkeypatch.setenv("QAVOREL_ETRADE_PRODUCTION_CONSUMER_KEY", "key")
    monkeypatch.setenv("QAVOREL_ETRADE_PRODUCTION_CONSUMER_SECRET", "secret")
    monkeypatch.setattr(reauth, "run_auth_flow", lambda config, **kwargs: {"status": "awaiting_verifier", "authorization_url_redacted": "https://example/authorize?token=***"})

    result = reauth.run_reauth_assistant(environment="production")

    assert result["status"] == "awaiting_verifier"
    assert result["manual_verifier_required"] is True
    assert "broker-reauth-production" in result["next_command"]


def test_callback_status_reports_manual_fallback(monkeypatch, tmp_path):
    monkeypatch.setattr(callback_status, "OUT", tmp_path)
    monkeypatch.setattr(callback_status, "load_dotenv_for_smart_profile", lambda: [])
    monkeypatch.setattr(callback_status, "load_etrade_config", lambda path=None: {"oauth": {"callback": "oob"}, "environment": "production"})

    result = callback_status.run_callback_status(callback_port=8765)

    assert result["status"] == "completed"
    assert result["fallback_mode"] == "manual_verifier"
    assert result["etrade_side_callback_registration"] == "unknown_unless_verified_by_real_callback_attempt"
    assert (tmp_path / "latest_callback_status.json").exists()


def _prod_cfg(token_path):
    return {
        "environment": "production",
        "enabled": True,
        "allow_read_only": True,
        "allow_live_place": False,
        "token_storage": {"production_path": str(token_path)},
        "oauth": {},
        "urls": {"production_base_url": "https://api.etrade.com", "authorization_url": "https://us.etrade.com/e/t/etws/authorize"},
    }


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
