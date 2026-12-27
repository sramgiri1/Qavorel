"""Dashboard-safe E*TRADE connection repair flow.

This module keeps OAuth repair server-side. Browser JavaScript only talks to the
local dashboard action API and never calls E*TRADE endpoints directly.
"""

from __future__ import annotations

import html
import json
import os
import re
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit

try:
    from zoneinfo import ZoneInfo
except Exception:  # pragma: no cover - Python <3.9 fallback is not expected here.
    ZoneInfo = None  # type: ignore[assignment]

from projects.alphahunter.automation.smart_profiles.profile_resolver import load_dotenv_for_smart_profile
from projects.alphahunter.branding.brand import PREVIEW_DESK_NAME
from projects.alphahunter.branding.brand_assets import data_uri_img_tag, favicon_data_uri
from projects.alphahunter.broker.etrade.etrade_account_selection import (
    load_account_selection,
    selection_html_path,
    selection_secure_path,
    write_account_selection,
)
from projects.alphahunter.broker.etrade.etrade_accounts import run_list_accounts
from projects.alphahunter.broker.etrade.etrade_auth_flow import _parse_token_response
from projects.alphahunter.broker.etrade.etrade_config import credentials_from_env, load_etrade_config
from projects.alphahunter.broker.etrade.etrade_http import ETradeHttpClient
from projects.alphahunter.broker.etrade.etrade_market_data import run_quote
from projects.alphahunter.broker.etrade.etrade_token_store import load_token, save_token
from projects.alphahunter.broker.etrade.etrade_types import OAuthToken


BROKER_DASHBOARD_DIR = Path("projects/alphahunter/output/dashboard/broker")
BROKER_STATE_JSON = BROKER_DASHBOARD_DIR / "latest_broker_connection_state.json"
BROKER_STATE_HTML = BROKER_DASHBOARD_DIR / "latest_broker_connection_state.html"
OAUTH_FLOW_JSON = BROKER_DASHBOARD_DIR / "latest_etrade_oauth_flow.json"
OAUTH_FLOW_HTML = BROKER_DASHBOARD_DIR / "latest_etrade_oauth_flow.html"
OAUTH_FLOW_SECURE_JSON = BROKER_DASHBOARD_DIR / "latest_etrade_oauth_flow.secure.json"
OAUTH_AUDIT_JSON = BROKER_DASHBOARD_DIR / "latest_etrade_oauth_audit.json"
OAUTH_AUDIT_HTML = BROKER_DASHBOARD_DIR / "latest_etrade_oauth_audit.html"
SMOKE_TEST_JSON = BROKER_DASHBOARD_DIR / "latest_etrade_smoke_test.json"
SMOKE_TEST_HTML = BROKER_DASHBOARD_DIR / "latest_etrade_smoke_test.html"
ACCOUNT_SELECTION_JSON = BROKER_DASHBOARD_DIR / "latest_etrade_account_selection.json"
ACCOUNT_SELECTION_HTML = BROKER_DASHBOARD_DIR / "latest_etrade_account_selection.html"
ACCOUNT_SELECTION_SECURE_JSON = BROKER_DASHBOARD_DIR / "latest_etrade_account_selection.secure.json"

OAUTH_ACTIONS = {
    "etrade_fix_connection",
    "etrade_renew_token",
    "etrade_start_manual_oauth_login",
    "etrade_submit_oauth_verifier",
    "etrade_list_accounts",
    "etrade_select_account",
    "etrade_test_quote",
    "etrade_cancel_oauth_flow",
    "etrade_revoke_token",
}

ENVIRONMENTS = {"sandbox", "production"}
VERIFIER_RE = re.compile(r"^[A-Za-z0-9-]{4,32}$")
_DOTENV_LOADED = False


def dashboard_etrade_action(action_type: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    _ensure_dotenv_loaded()
    payload = dict(payload or {})
    environment = _environment(payload.get("environment") or "sandbox")
    if action_type == "etrade_fix_connection":
        result = fix_connection(environment=environment)
    elif action_type == "etrade_renew_token":
        result = renew_token(environment=environment)
    elif action_type == "etrade_start_manual_oauth_login":
        result = start_manual_oauth_login(environment=environment, ttl_minutes=int(payload.get("ttl_minutes") or 5))
    elif action_type == "etrade_submit_oauth_verifier":
        result = submit_oauth_verifier(environment=environment, flow_id=str(payload.get("flow_id") or ""), verifier_code=str(payload.get("verifier_code") or ""))
    elif action_type == "etrade_list_accounts":
        result = list_accounts_for_dashboard(environment=environment)
    elif action_type == "etrade_select_account":
        result = select_account_for_dashboard(environment=environment, account_ref_id=str(payload.get("account_ref_id") or ""))
    elif action_type == "etrade_test_quote":
        result = run_smoke_test(environment=environment, symbol=str(payload.get("symbol") or "SPY"))
    elif action_type == "etrade_cancel_oauth_flow":
        result = cancel_oauth_flow(environment=environment, flow_id=str(payload.get("flow_id") or ""))
    elif action_type == "etrade_revoke_token":
        result = revoke_token(environment=environment)
    else:
        raise ValueError(f"Unsupported E*TRADE dashboard action: {action_type}")
    _write_oauth_action_audit(action_type, environment, result)
    build_broker_connection_state(write=True)
    return result


def build_broker_connection_state(*, write: bool = False) -> dict[str, Any]:
    _ensure_dotenv_loaded()
    environments = [connection_card("sandbox"), connection_card("production")]
    payload = {
        "generated_at": _utc_now(),
        "broker": "etrade",
        "title": "Broker Connections",
        "environments": environments,
        "warnings": [warning for env in environments for warning in env.get("warnings", [])],
        "errors": [error for env in environments for error in env.get("errors", [])],
        "production_place_called": False,
        "production_endpoint_used": False,
        "live_orders_placed": 0,
        "tokens_redacted": True,
    }
    if write:
        _write_json_html(BROKER_STATE_JSON, BROKER_STATE_HTML, payload, "E*TRADE Broker Connection State")
    return payload


def _ensure_dotenv_loaded() -> None:
    global _DOTENV_LOADED
    if _DOTENV_LOADED:
        return
    load_dotenv_for_smart_profile()
    _DOTENV_LOADED = True


def connection_card(environment: str) -> dict[str, Any]:
    env = _environment(environment)
    cfg = _config_for_env(env)
    creds = credentials_from_env(env)
    token = load_token(config=cfg)
    token_info = _token_info(token, expected_environment=env)
    account = load_account_selection(environment=env)
    account_present = bool(account and account.get("account_id_key"))
    smoke = _latest_smoke_for_env(env)
    credentials_present = bool(creds.get("consumer_key") and creds.get("consumer_secret"))
    state = _repair_state(token_info, credentials_present=credentials_present, account_present=account_present)
    status = _connection_status(state)
    warnings: list[str] = []
    errors: list[str] = []
    if not credentials_present:
        warnings.append("E*TRADE consumer key/secret are not configured for this environment.")
    if token_info.get("next_expiry") == "today_midnight_et":
        warnings.append("E*TRADE access tokens expire at midnight ET.")
    if env == "production":
        warnings.append("Production place remains disabled. Production preview only.")
    pending_flow = _latest_pending_oauth_flow(env)
    return {
        "environment": env,
        "display_name": "Sandbox E*TRADE" if env == "sandbox" else "Production Preview E*TRADE",
        "status": status,
        "repair_state": state,
        "token_status": token_info.get("token_status"),
        "token_present": token_info.get("token_present"),
        "token_type": token_info.get("token_type"),
        "account_status": "selected" if account_present else "missing",
        "account_selected": account_present,
        "account_masked": _mask_account(account.get("account_id") if account else None),
        "account_key_preview": _preview_key(account.get("account_id_key") if account else None),
        "last_smoke_test": smoke.get("status") or "never",
        "last_smoke_test_at": smoke.get("generated_at") or "",
        "next_expiry": "Today at midnight ET" if token_info.get("next_expiry") == "today_midnight_et" else "unknown",
        "credentials_present": credentials_present,
        "oauth_flow_waiting": bool(pending_flow),
        "oauth_flow_id": pending_flow.get("flow_id", ""),
        "oauth_flow_expires_at": pending_flow.get("expires_at", ""),
        "production_place_enabled": False,
        "live_trading_locked": True,
        "primary_button_label": _primary_button_label(state),
        "warnings": warnings,
        "errors": errors,
    }


def fix_connection(*, environment: str) -> dict[str, Any]:
    env = _environment(environment)
    card = connection_card(env)
    state = str(card.get("repair_state") or "")
    if state == "healthy":
        smoke = run_smoke_test(environment=env)
        if smoke.get("status") != "succeeded" and card.get("token_status") == "active":
            renewed = renew_token(environment=env)
            if renewed.get("status") in {"connected", "succeeded"}:
                return renewed
        return {
            "status": "connected" if smoke.get("status") == "succeeded" else "failed",
            "message": "E*TRADE connection is active. Smoke test completed.",
            "environment": env,
            "repair_state": "connected" if smoke.get("status") == "succeeded" else "failed",
            "smoke_test": _safe_smoke(smoke),
            "production_endpoint_used": False,
            "production_place_called": False,
            "live_orders_placed": 0,
        }
    if state == "token_inactive_renewable":
        renewed = renew_token(environment=env)
        if renewed.get("status") in {"connected", "succeeded"}:
            return renewed
        return start_manual_oauth_login(environment=env)
    if state == "account_selection_required":
        return list_accounts_for_dashboard(environment=env)
    return start_manual_oauth_login(environment=env)


def start_manual_oauth_login(*, environment: str, ttl_minutes: int = 5) -> dict[str, Any]:
    env = _environment(environment)
    ttl = max(1, min(int(ttl_minutes or 5), 10))
    cfg = _config_for_env(env)
    creds = credentials_from_env(env)
    if not creds.get("consumer_key") or not creds.get("consumer_secret"):
        result = _base_action_result(env, "failed", "E*TRADE consumer key/secret are not configured.")
        result["repair_state"] = "failed"
        _write_oauth_flow(result)
        return result
    try:
        client = ETradeHttpClient(cfg)
        response = client.request("GET", str((cfg.get("oauth") or {}).get("request_token_path") or "/oauth/request_token"), extra_oauth_params={"oauth_callback": (cfg.get("oauth") or {}).get("callback", "oob")})
        token_payload = _parse_token_response(response.text)
        request_token = token_payload.get("oauth_token")
        request_secret = token_payload.get("oauth_token_secret")
        if not request_token or not request_secret:
            raise RuntimeError("Request token response did not include OAuth token fields.")
        now = _utc_dt()
        flow_id = f"etrade-{env}-{uuid.uuid4().hex[:12]}"
        expires_at = (now + timedelta(minutes=ttl)).isoformat().replace("+00:00", "Z")
        authorization_url = _authorization_url(cfg, creds.get("consumer_key") or "", request_token)
        secure = {
            "flow_id": flow_id,
            "environment": env,
            "request_token": request_token,
            "request_token_secret": request_secret,
            "started_at": now.isoformat().replace("+00:00", "Z"),
            "expires_at": expires_at,
            "status": "waiting_for_verifier",
        }
        _write_secure_flow(secure)
        result = {
            **_base_action_result(env, "login_url_ready", "A new E*TRADE login tab can be opened. Paste the verifier code back into Qavorel."),
            "repair_state": "waiting_for_verifier",
            "flow_id": flow_id,
            "expires_at": expires_at,
            "authorization_url": authorization_url,
            "authorization_url_redacted": _redact_auth_url(authorization_url),
            "login_flow_started": True,
            "verifier_submitted": False,
            "verifier_redacted": True,
        }
        _write_oauth_flow(result)
        return result
    except Exception as exc:
        result = _base_action_result(env, "failed", f"Could not start E*TRADE OAuth login: {_safe_error(exc)}")
        result["repair_state"] = "failed"
        _write_oauth_flow(result)
        return result


def submit_oauth_verifier(*, environment: str, flow_id: str, verifier_code: str) -> dict[str, Any]:
    env = _environment(environment)
    flow = _read_secure_flow(flow_id)
    if not flow or flow.get("environment") != env:
        result = _base_action_result(env, "failed", "Login flow is missing or expired. Click Fix E*TRADE Connection again.")
        result["repair_state"] = "token_expired_login_required"
        _write_oauth_flow(result)
        return result
    if _is_expired(flow.get("expires_at")):
        flow["status"] = "expired"
        _write_secure_flow(flow)
        result = _base_action_result(env, "failed", "Login flow expired. Click Fix E*TRADE Connection again.")
        result["repair_state"] = "token_expired_login_required"
        _write_oauth_flow(result)
        from projects.alphahunter.broker.broker_alerts import ALERT_OAUTH_TOKEN_EXPIRY, emit_broker_alert

        emit_broker_alert(ALERT_OAUTH_TOKEN_EXPIRY, message="E*TRADE OAuth login flow expired.", environment=env, details={"flow_id": flow_id})
        return result
    verifier = str(verifier_code or "").strip()
    if not VERIFIER_RE.match(verifier):
        result = _base_action_result(env, "failed", "Verifier code format is invalid.")
        result["repair_state"] = "waiting_for_verifier"
        _write_oauth_flow(result)
        return result
    cfg = _config_for_env(env)
    try:
        request_token = OAuthToken(
            token=str(flow["request_token"]),
            token_secret=str(flow["request_token_secret"]),
            issued_at=str(flow.get("started_at") or _utc_now()),
            environment=env,
            token_type="request_token",
        )
        client = ETradeHttpClient(cfg)
        response = client.request("GET", str((cfg.get("oauth") or {}).get("access_token_path") or "/oauth/access_token"), token=request_token, extra_oauth_params={"oauth_verifier": verifier})
        token_payload = _parse_token_response(response.text)
        access_token = token_payload.get("oauth_token")
        access_secret = token_payload.get("oauth_token_secret")
        if not access_token or not access_secret:
            raise RuntimeError("Access token response did not include OAuth token fields.")
        save_token(OAuthToken(token=access_token, token_secret=access_secret, issued_at=_utc_now(), environment=env, token_type="access_token"), config=cfg)
        _clear_secure_flow(flow_id)
        accounts = list_accounts_for_dashboard(environment=env)
        account_required = accounts.get("repair_state") == "account_selection_required"
        smoke = None if account_required else run_smoke_test(environment=env)
        result = {
            **_base_action_result(env, "account_selection_required" if account_required else "connected", "E*TRADE login completed. Running connection test." if not account_required else "E*TRADE login completed. Account selection is required."),
            "repair_state": "account_selection_required" if account_required else "connected",
            "flow_id": flow_id,
            "verifier_submitted": True,
            "verifier_redacted": True,
            "token_stored": True,
            "account_selection_required": account_required,
            "accounts": accounts.get("accounts", []),
            "smoke_test": _safe_smoke(smoke or {}),
        }
        _write_oauth_flow(result)
        return result
    except Exception as exc:
        result = _base_action_result(env, "failed", f"Verifier exchange failed: {_safe_error(exc)}")
        result.update({"repair_state": "waiting_for_verifier", "verifier_submitted": True, "verifier_redacted": True, "token_stored": False})
        _write_oauth_flow(result)
        return result


def renew_token(*, environment: str) -> dict[str, Any]:
    env = _environment(environment)
    cfg = _config_for_env(env)
    token = load_token(config=cfg)
    if not token:
        return start_manual_oauth_login(environment=env)
    if getattr(token, "token_type", "access_token") != "access_token":
        return start_manual_oauth_login(environment=env)
    try:
        client = ETradeHttpClient(cfg, token=token)
        response = client.request("GET", str((cfg.get("oauth") or {}).get("renew_token_path") or "/oauth/renew_access_token"), token=token)
        smoke = run_smoke_test(environment=env)
        result = {
            **_base_action_result(env, "connected" if smoke.get("status") == "succeeded" else "failed", "E*TRADE session renewed. Smoke test completed."),
            "repair_state": "connected" if smoke.get("status") == "succeeded" else "failed",
            "http_status": response.status_code,
            "token_stored": True,
            "smoke_test": _safe_smoke(smoke),
        }
        _write_oauth_flow(result)
        return result
    except Exception as exc:
        result = _base_action_result(env, "failed", f"Renew session failed: {_safe_error(exc)}")
        result["repair_state"] = "token_expired_login_required"
        _write_oauth_flow(result)
        return result


def list_accounts_for_dashboard(*, environment: str) -> dict[str, Any]:
    env = _environment(environment)
    cfg = _config_for_env(env)
    payload = run_list_accounts(config=cfg, save_raw=True, save_secure=True, discover_account_id_key=False)
    accounts = _accounts_from_latest(env)
    selection = load_account_selection(environment=env)
    selection_present = bool(selection and selection.get("account_id_key"))
    result = {
        **_base_action_result(env, "account_selection_required" if accounts and not selection_present else str(payload.get("status") or "failed"), "Select an E*TRADE account." if accounts and not selection_present else str(payload.get("message") or "Account list completed.")),
        "repair_state": "account_selection_required" if accounts and not selection_present else ("connected" if selection_present else "failed"),
        "account_selection_required": bool(accounts and not selection_present),
        "account_selected": selection_present,
        "accounts": [_display_account(account, env) for account in accounts],
        "warnings": payload.get("warnings", []),
        "errors": payload.get("errors", []),
    }
    _write_account_selection(result, secure_accounts=accounts)
    return result


def select_account_for_dashboard(*, environment: str, account_ref_id: str) -> dict[str, Any]:
    env = _environment(environment)
    secure = _read_secure_accounts()
    accounts = [a for a in secure.get("accounts", []) if a.get("environment") == env]
    selected = next((a for a in accounts if str(a.get("account_ref_id")) == str(account_ref_id)), None)
    if not selected:
        result = _base_action_result(env, "failed", "Selected account was not found or expired. List accounts again.")
        result["repair_state"] = "account_selection_required"
        return result
    write_account_selection(selected, environment=env, source="dashboard_broker_connection")
    smoke = run_smoke_test(environment=env)
    result = {
        **_base_action_result(env, "connected" if smoke.get("status") == "succeeded" else "failed", "Account selected. Connection test completed."),
        "repair_state": "connected" if smoke.get("status") == "succeeded" else "failed",
        "account_selected": True,
        "account_ref_id": account_ref_id,
        "smoke_test": _safe_smoke(smoke),
    }
    _write_account_selection(result)
    return result


def run_smoke_test(*, environment: str, symbol: str = "SPY") -> dict[str, Any]:
    env = _environment(environment)
    cfg = _config_for_env(env)
    quote = run_quote([_safe_symbol(symbol)], config=cfg)
    accounts = run_list_accounts(config=cfg, save_raw=False, save_secure=True, discover_account_id_key=False)
    selection = load_account_selection(environment=env)
    account_selected = bool(selection and selection.get("account_id_key"))
    quote_ok = quote.get("status") == "succeeded"
    account_ok = accounts.get("status") == "succeeded"
    status = "succeeded" if quote_ok and account_ok and account_selected else "failed"
    payload = {
        "generated_at": _utc_now(),
        "broker": "etrade",
        "environment": env,
        "status": status,
        "quote_status": "passed" if quote_ok else str(quote.get("status") or "failed"),
        "account_status": "passed" if account_ok else str(accounts.get("status") or "failed"),
        "account_selected": account_selected,
        "provider": "etrade",
        "symbol": _safe_symbol(symbol),
        "production_endpoint_used": False,
        "production_place_called": False,
        "live_orders_placed": 0,
        "warnings": list(quote.get("warnings", [])) + list(accounts.get("warnings", [])),
        "errors": list(quote.get("errors", [])) + list(accounts.get("errors", [])),
    }
    _write_json_html(SMOKE_TEST_JSON, SMOKE_TEST_HTML, payload, "E*TRADE Smoke Test")
    return payload


def cancel_oauth_flow(*, environment: str, flow_id: str) -> dict[str, Any]:
    env = _environment(environment)
    _clear_secure_flow(flow_id)
    result = _base_action_result(env, "cancelled", "E*TRADE login flow cancelled.")
    result["repair_state"] = connection_card(env).get("repair_state")
    _write_oauth_flow(result)
    return result


def revoke_token(*, environment: str) -> dict[str, Any]:
    env = _environment(environment)
    cfg = _config_for_env(env)
    token = load_token(config=cfg)
    if not token:
        result = _base_action_result(env, "failed", "No stored access token found.")
        _write_oauth_flow(result)
        return result
    try:
        client = ETradeHttpClient(cfg, token=token)
        response = client.request("GET", str((cfg.get("oauth") or {}).get("revoke_token_path") or "/oauth/revoke_access_token"), token=token)
        result = {
            **_base_action_result(env, "succeeded", "E*TRADE revoke token request sent."),
            "http_status": response.status_code,
            "repair_state": "token_missing_login_required",
        }
        _write_oauth_flow(result)
        return result
    except Exception as exc:
        result = _base_action_result(env, "failed", f"Revoke token failed: {_safe_error(exc)}")
        _write_oauth_flow(result)
        return result


def safe_action_data(result: dict[str, Any]) -> dict[str, Any]:
    """Return data safe for status files. The live response may include a login URL."""

    safe = _redact_for_artifact(result)
    safe.pop("authorization_url", None)
    return safe


def _config_for_env(environment: str) -> dict[str, Any]:
    cfg = load_etrade_config()
    cfg["environment"] = _environment(environment)
    return cfg


def _environment(value: Any) -> str:
    env = str(value or "sandbox").strip().lower()
    if env not in ENVIRONMENTS:
        raise ValueError("environment must be sandbox or production.")
    return env


def _token_info(token: OAuthToken | None, *, expected_environment: str) -> dict[str, Any]:
    if not token:
        return {"token_present": False, "token_status": "missing", "token_type": "none", "next_expiry": "unknown", "same_day": False}
    token_type = getattr(token, "token_type", "access_token")
    if token.environment != expected_environment:
        return {"token_present": True, "token_status": "invalid", "token_type": token_type, "next_expiry": "unknown", "same_day": False}
    if token_type != "access_token":
        return {"token_present": True, "token_status": "request_token_only", "token_type": token_type, "next_expiry": "unknown", "same_day": False}
    same_day = _issued_same_et_day(token.issued_at)
    return {
        "token_present": True,
        "token_status": "active" if same_day else "expired",
        "token_type": token_type,
        "next_expiry": "today_midnight_et" if same_day else "expired_midnight_et",
        "same_day": same_day,
    }


def _repair_state(token_info: dict[str, Any], *, credentials_present: bool, account_present: bool) -> str:
    if not credentials_present:
        return "token_missing_login_required"
    status = str(token_info.get("token_status"))
    if status == "active" and account_present:
        return "healthy"
    if status == "active" and not account_present:
        return "account_selection_required"
    if status == "expired":
        return "token_expired_login_required"
    if status == "missing":
        return "token_missing_login_required"
    if status == "invalid":
        return "token_invalid_login_required"
    if status == "request_token_only":
        return "token_invalid_login_required"
    return "token_invalid_login_required"


def _connection_status(repair_state: str) -> str:
    return {
        "healthy": "Connected",
        "token_inactive_renewable": "Needs Renew",
        "token_expired_login_required": "Needs Login",
        "token_missing_login_required": "Needs Login",
        "token_invalid_login_required": "Needs Login",
        "account_selection_required": "Needs Account",
        "connected": "Connected",
    }.get(repair_state, "Failed")


def _primary_button_label(repair_state: str) -> str:
    return {
        "healthy": "Connected",
        "token_inactive_renewable": "Renew Session",
        "account_selection_required": "Select Account",
        "connected": "Connected",
    }.get(repair_state, "Fix E*TRADE Connection")


def _issued_same_et_day(value: Any) -> bool:
    try:
        issued = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if issued.tzinfo is None:
            issued = issued.replace(tzinfo=timezone.utc)
        if ZoneInfo:
            eastern = ZoneInfo("America/New_York")
            return issued.astimezone(eastern).date() == datetime.now(eastern).date()
        return issued.date() == datetime.now(timezone.utc).date()
    except Exception:
        return False


def _authorization_url(config: dict[str, Any], consumer_key: str, request_token: str) -> str:
    return f"{config.get('urls', {}).get('authorization_url')}?{urlencode({'key': consumer_key, 'token': request_token})}"


def _redact_auth_url(url: str) -> str:
    parsed = urlsplit(url)
    redacted = []
    for key, value in parse_qs(parsed.query, keep_blank_values=True).items():
        redacted.append((key, "***" if key.lower() in {"key", "token", "oauth_token"} else value[0] if value else ""))
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, urlencode(redacted), parsed.fragment))


def _write_secure_flow(payload: dict[str, Any]) -> None:
    BROKER_DASHBOARD_DIR.mkdir(parents=True, exist_ok=True)
    OAUTH_FLOW_SECURE_JSON.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    _chmod_600(OAUTH_FLOW_SECURE_JSON)


def _read_secure_flow(flow_id: str) -> dict[str, Any]:
    if not OAUTH_FLOW_SECURE_JSON.exists():
        return {}
    try:
        payload = json.loads(OAUTH_FLOW_SECURE_JSON.read_text(encoding="utf-8"))
    except Exception:
        return {}
    if str(payload.get("flow_id")) != str(flow_id):
        return {}
    return payload if isinstance(payload, dict) else {}


def _latest_pending_oauth_flow(environment: str) -> dict[str, Any]:
    if not OAUTH_FLOW_SECURE_JSON.exists():
        return {}
    try:
        flow = json.loads(OAUTH_FLOW_SECURE_JSON.read_text(encoding="utf-8"))
    except Exception:
        return {}
    if not isinstance(flow, dict):
        return {}
    if flow.get("environment") != environment:
        return {}
    if flow.get("status") != "waiting_for_verifier":
        return {}
    if _is_expired(flow.get("expires_at")):
        return {}
    return {
        "flow_id": str(flow.get("flow_id") or ""),
        "expires_at": str(flow.get("expires_at") or ""),
    }


def _clear_secure_flow(flow_id: str) -> None:
    if not OAUTH_FLOW_SECURE_JSON.exists():
        return
    flow = _read_secure_flow(flow_id)
    if flow:
        try:
            OAUTH_FLOW_SECURE_JSON.unlink()
        except OSError:
            pass


def _write_oauth_flow(payload: dict[str, Any]) -> None:
    _write_json_html(OAUTH_FLOW_JSON, OAUTH_FLOW_HTML, _redact_for_artifact(payload), "E*TRADE OAuth Flow")


def _write_oauth_action_audit(action_type: str, environment: str, result: dict[str, Any]) -> None:
    record = {
        "action_id": result.get("action_id"),
        "action_type": action_type,
        "environment": environment,
        "requested_at": result.get("generated_at") or _utc_now(),
        "status": result.get("status"),
        "state_before": result.get("state_before"),
        "state_after": result.get("repair_state"),
        "login_flow_started": bool(result.get("login_flow_started")),
        "verifier_submitted": bool(result.get("verifier_submitted")),
        "verifier_redacted": True,
        "token_stored": bool(result.get("token_stored")),
        "account_selection_required": bool(result.get("account_selection_required")),
        "account_selected": bool(result.get("account_selected")),
        "smoke_test_status": (result.get("smoke_test") or {}).get("status"),
        "production_endpoint_used": False,
        "production_place_called": False,
        "live_orders_placed": 0,
        "warnings": result.get("warnings", []),
        "errors": result.get("errors", []),
    }
    _write_json_html(OAUTH_AUDIT_JSON, OAUTH_AUDIT_HTML, _redact_for_artifact(record), "E*TRADE OAuth Audit")


def _write_account_selection(payload: dict[str, Any], *, secure_accounts: list[dict[str, Any]] | None = None) -> None:
    _write_json_html(ACCOUNT_SELECTION_JSON, ACCOUNT_SELECTION_HTML, _redact_for_artifact(payload), "E*TRADE Account Selection")
    if secure_accounts is not None:
        secure = {"generated_at": _utc_now(), "accounts": secure_accounts}
        ACCOUNT_SELECTION_SECURE_JSON.write_text(json.dumps(secure, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        _chmod_600(ACCOUNT_SELECTION_SECURE_JSON)


def _read_secure_accounts() -> dict[str, Any]:
    if not ACCOUNT_SELECTION_SECURE_JSON.exists():
        return {}
    try:
        loaded = json.loads(ACCOUNT_SELECTION_SECURE_JSON.read_text(encoding="utf-8"))
        return loaded if isinstance(loaded, dict) else {}
    except Exception:
        return {}


def _accounts_from_latest(environment: str) -> list[dict[str, Any]]:
    normalized_path = Path("projects/alphahunter/output/broker/etrade/accounts/latest_accounts_normalized.secure.json")
    if environment == "production":
        normalized_path = Path("projects/alphahunter/output/broker/etrade/accounts/production/latest_accounts_normalized.secure.json")
    if not normalized_path.exists():
        return []
    try:
        payload = json.loads(normalized_path.read_text(encoding="utf-8"))
    except Exception:
        return []
    accounts = []
    for account in payload.get("accounts", []):
        if not isinstance(account, dict) or not account.get("account_id_key"):
            continue
        ref_id = f"{environment}-{account.get('account_index')}"
        accounts.append({**account, "environment": environment, "account_ref_id": ref_id})
    return accounts


def _display_account(account: dict[str, Any], environment: str) -> dict[str, Any]:
    return {
        "account_ref_id": account.get("account_ref_id") or f"{environment}-{account.get('account_index')}",
        "nickname": account.get("account_name") or f"Account {account.get('account_index')}",
        "account_type": account.get("account_type") or "unknown",
        "environment": environment,
        "masked_account_id": _mask_account(account.get("account_id")),
        "account_id_key_preview": _preview_key(account.get("account_id_key")),
        "selected": False,
    }


def _latest_smoke_for_env(environment: str) -> dict[str, Any]:
    if not SMOKE_TEST_JSON.exists():
        return {}
    try:
        payload = json.loads(SMOKE_TEST_JSON.read_text(encoding="utf-8"))
    except Exception:
        return {}
    if payload.get("environment") != environment:
        return {}
    return payload if isinstance(payload, dict) else {}


def _safe_smoke(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "generated_at": payload.get("generated_at"),
        "status": payload.get("status"),
        "quote_status": payload.get("quote_status"),
        "account_status": payload.get("account_status"),
        "account_selected": payload.get("account_selected"),
        "environment": payload.get("environment"),
        "provider": payload.get("provider"),
        "warnings": payload.get("warnings", []),
        "errors": payload.get("errors", []),
    }


def _base_action_result(environment: str, status: str, message: str) -> dict[str, Any]:
    return {
        "generated_at": _utc_now(),
        "broker": "etrade",
        "environment": environment,
        "status": status,
        "message": message,
        "tokens_redacted": True,
        "verifier_redacted": True,
        "production_endpoint_used": False,
        "production_place_called": False,
        "live_orders_placed": 0,
        "warnings": [],
        "errors": [],
    }


def _write_json_html(json_path: Path, html_path: Path, payload: dict[str, Any], title: str) -> None:
    json_path.parent.mkdir(parents=True, exist_ok=True)
    safe = _redact_for_artifact(payload)
    json_path.write_text(json.dumps(safe, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    rows = "".join(
        f"<tr><th>{html.escape(str(key))}</th><td><pre>{html.escape(json.dumps(value, indent=2, sort_keys=True) if isinstance(value, (dict, list)) else str(value))}</pre></td></tr>"
        for key, value in safe.items()
    )
    html_path.write_text(
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>{html.escape(PREVIEW_DESK_NAME)} {html.escape(title)}</title>"
        f"<link rel='icon' href='{favicon_data_uri()}'>"
        "<style>body{font-family:Arial,sans-serif;color:#111827;margin:28px}.brand{display:flex;gap:10px;align-items:center}.brand img{width:48px;height:auto}table{border-collapse:collapse;width:100%}th,td{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left;vertical-align:top}pre{white-space:pre-wrap;margin:0}</style>"
        "</head><body>"
        f"<div class='brand'>{data_uri_img_tag('icon_mark', width=48)}<h1>{html.escape(title)}</h1></div><table>{rows}</table></body></html>",
        encoding="utf-8",
    )


def _redact_for_artifact(value: Any) -> Any:
    if isinstance(value, dict):
        safe: dict[str, Any] = {}
        for key, item in value.items():
            lower = str(key).lower()
            if lower in {"authorization_url"}:
                continue
            if any(part in lower for part in ["secret", "token", "verifier", "authorization", "account_id_key", "accountidkey"]):
                if lower in {"tokens_redacted", "verifier_redacted", "token_stored", "token_present", "token_type", "token_status"}:
                    safe[key] = item
                elif "account_id_key_preview" in lower or "account_key_preview" in lower:
                    safe[key] = _preview_key(item)
                else:
                    safe[key] = "redacted" if item not in {None, False, ""} else item
            elif lower in {"account_id", "account"}:
                safe[key] = _mask_account(item)
            else:
                safe[key] = _redact_for_artifact(item)
        return safe
    if isinstance(value, list):
        return [_redact_for_artifact(item) for item in value]
    if isinstance(value, str):
        return value.replace("oauth_verifier", "verifier_redacted")
    return value


def _mask_account(value: Any) -> str:
    if value in {None, ""}:
        return ""
    text = str(value)
    return "****" + text[-4:] if len(text) > 4 else "****"


def _preview_key(value: Any) -> str:
    if value in {None, ""}:
        return ""
    text = str(value)
    if len(text) <= 8:
        return "***"
    return f"****{text[-4:]}"


def _safe_symbol(value: Any) -> str:
    text = str(value or "SPY").strip().upper()
    return text if re.match(r"^[A-Z][A-Z0-9.\-]{0,9}$", text) else "SPY"


def _safe_error(exc: Exception) -> str:
    text = f"{type(exc).__name__}: {exc}"
    text = re.sub(r"(?i)(oauth[_-]?token|oauth[_-]?verifier|consumer[_-]?secret|accountIdKey)=?[^\\s&]+", r"\1=redacted", text)
    return text[-500:]


def _is_expired(value: Any) -> bool:
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt <= _utc_dt()
    except Exception:
        return True


def _chmod_600(path: Path) -> None:
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def _utc_dt() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def _utc_now() -> str:
    return _utc_dt().isoformat().replace("+00:00", "Z")
