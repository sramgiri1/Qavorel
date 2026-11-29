"""CLI for native E*TRADE OAuth flows."""

from __future__ import annotations

import argparse
import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, parse_qsl, urlencode, urlsplit, urlunsplit

from projects.alphahunter.branding.brand import PREVIEW_DESK_NAME
from projects.alphahunter.branding.brand_assets import data_uri_img_tag, favicon_data_uri
from projects.alphahunter.broker.broker_audit import write_audit_event
from projects.alphahunter.broker.broker_redaction import redact

from .etrade_config import base_url, credentials_from_env, load_etrade_config
from .etrade_http import ETradeHttpClient
from .etrade_token_store import load_token, save_token, token_status_report
from .etrade_types import OAuthToken

AUTH_OUT = Path("projects/alphahunter/output/broker/etrade/auth")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=f"Native {PREVIEW_DESK_NAME} E*TRADE OAuth flow")
    parser.add_argument("--login-sandbox", action="store_true")
    parser.add_argument("--login-production", action="store_true")
    parser.add_argument("--renew", action="store_true")
    parser.add_argument("--revoke", action="store_true")
    parser.add_argument("--verifier")
    parser.add_argument("--config")
    args = parser.parse_args(argv)

    config = load_etrade_config(args.config)
    if args.login_production:
        config["environment"] = "production"
    if args.login_sandbox:
        config["environment"] = "sandbox"
    result = run_auth_flow(config, login=args.login_sandbox or args.login_production, renew=args.renew, revoke=args.revoke, verifier=args.verifier)
    _write_auth_status(result)
    print(_status_line(result))
    return 0 if result.get("status") not in {"failed"} else 2


def run_auth_flow(config: dict[str, Any], *, login: bool = False, renew: bool = False, revoke: bool = False, verifier: str | None = None) -> dict[str, Any]:
    creds = credentials_from_env(str(config.get("environment") or "sandbox"))
    result: dict[str, Any] = {
        "generated_at": _utc_now(),
        "broker": "etrade",
        "environment": config.get("environment", "sandbox"),
        "base_url": base_url(config),
        "credentials_present": bool(creds.get("consumer_key") and creds.get("consumer_secret")),
        "tokens_redacted": True,
        "status": "noop",
        "message": "No OAuth action requested.",
    }
    if not result["credentials_present"]:
        result.update({"status": "blocked_missing_credentials", "message": "E*TRADE consumer key/secret are not configured."})
        write_audit_event("broker_login", environment=str(config.get("environment")), status="blocked", message=result["message"])
        return result
    client = ETradeHttpClient(config)
    oauth_cfg = config.get("oauth", {})
    if login and not verifier:
        path = oauth_cfg.get("request_token_path", "/oauth/request_token")
        response = client.request("GET", path, extra_oauth_params={"oauth_callback": oauth_cfg.get("callback", "oob")})
        token_payload = _parse_token_response(response.text)
        request_token = token_payload.get("oauth_token")
        request_secret = token_payload.get("oauth_token_secret")
        if request_token and request_secret:
            token = OAuthToken(token=request_token, token_secret=request_secret, issued_at=_utc_now(), environment=str(config.get("environment")), token_type="request_token")
            save_token(token, config=config)
            authorization_url = f"{config.get('urls', {}).get('authorization_url')}?key={creds.get('consumer_key')}&token={request_token}"
            result.update({
                "status": "awaiting_verifier",
                "authorization_url_redacted": _redact_auth_url(authorization_url),
                "_authorization_url_private": authorization_url,
                "message": "Open authorization URL, then rerun with --verifier.",
            })
            write_audit_event("broker_login", environment=str(config.get("environment")), status="awaiting_verifier", details={"authorization_url_redacted": _redact_auth_url(authorization_url)})
        else:
            result.update({"status": "failed", "message": "Request token response did not include OAuth token fields."})
        return redact(result)
    if login and verifier:
        request_token = load_token(config=config)
        if not request_token:
            result.update({"status": "failed", "message": "Request token is missing; run login without --verifier first."})
            return result
        path = oauth_cfg.get("access_token_path", "/oauth/access_token")
        response = client.request("GET", path, token=request_token, extra_oauth_params={"oauth_verifier": verifier})
        token_payload = _parse_token_response(response.text)
        access_token = token_payload.get("oauth_token")
        access_secret = token_payload.get("oauth_token_secret")
        if not access_token or not access_secret:
            result.update({"status": "failed", "message": "Access token response did not include OAuth token fields."})
            return result
        save_token(OAuthToken(token=access_token, token_secret=access_secret, issued_at=_utc_now(), environment=str(config.get("environment")), token_type="access_token"), config=config)
        result.update({"status": "authenticated", "message": "Access token stored securely.", "token_status": token_status_report(config=config)})
        write_audit_event("broker_login", environment=str(config.get("environment")), status="succeeded", message="OAuth access token stored.")
        return redact(result)
    if renew or revoke:
        token = load_token(config=config)
        if not token:
            result.update({"status": "blocked_missing_token", "message": "No stored access token found."})
            return result
        path = oauth_cfg.get("renew_token_path" if renew else "revoke_token_path", "/oauth/renew_access_token" if renew else "/oauth/revoke_access_token")
        response = client.request("GET", path, token=token)
        result.update({"status": "succeeded", "message": "Token renew request sent." if renew else "Token revoke request sent.", "http_status": response.status_code})
        write_audit_event("token_renewal" if renew else "token_revoke", environment=str(config.get("environment")), status="succeeded")
        return redact(result)
    return result


def _parse_token_response(text: str) -> dict[str, str]:
    parsed = parse_qs(text or "", keep_blank_values=True)
    return {key: values[0] for key, values in parsed.items() if values}


def _write_auth_status(payload: dict[str, Any]) -> None:
    AUTH_OUT.mkdir(parents=True, exist_ok=True)
    safe_payload = {key: value for key, value in redact(payload).items() if not str(key).startswith("_")}
    (AUTH_OUT / "latest_auth_status.json").write_text(json.dumps(safe_payload, indent=2, sort_keys=True), encoding="utf-8")
    rows = "".join(f"<tr><th>{html.escape(str(k))}</th><td>{html.escape(str(v))}</td></tr>" for k, v in safe_payload.items())
    link = f"<p>Authorization URL: <code>{html.escape(str(safe_payload.get('authorization_url_redacted')))}</code></p>" if safe_payload.get("authorization_url_redacted") else ""
    (AUTH_OUT / "latest_auth_status.html").write_text(
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>{html.escape(PREVIEW_DESK_NAME)} E*TRADE Auth Status</title>"
        f"<link rel='icon' href='{favicon_data_uri()}'>"
        "<style>body{font-family:Arial,sans-serif;color:#111827;margin:28px}.brand{display:flex;gap:10px;align-items:center}.brand img{width:48px;height:auto}table{border-collapse:collapse;width:100%}th,td{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left}</style>"
        "</head><body>"
        f"<div class='brand'>{data_uri_img_tag('icon_mark', width=48)}<h1>{html.escape(PREVIEW_DESK_NAME)} E*TRADE Auth Status</h1></div>{link}<table>{rows}</table></body></html>",
        encoding="utf-8",
    )


def _status_line(payload: dict[str, Any]) -> str:
    line = f"E*TRADE auth status: {payload.get('status')} - {payload.get('message')}"
    if payload.get("_authorization_url_private"):
        line += f"\nAuthorization URL: {payload['_authorization_url_private']}"
    return line


def _redact_auth_url(url: str) -> str:
    parsed = urlsplit(url)
    query = []
    for key, value in parse_qsl(parsed.query, keep_blank_values=True):
        query.append((key, "***" if key.lower() in {"key", "token"} else value))
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, urlencode(query), parsed.fragment))


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


if __name__ == "__main__":
    raise SystemExit(main())
