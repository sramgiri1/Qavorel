"""Daily E*TRADE OAuth reauthorization assistant."""

from __future__ import annotations

import argparse
import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from projects.alphahunter.automation.smart_profiles.profile_resolver import load_dotenv_for_smart_profile
from projects.alphahunter.broker.broker_audit import write_audit_event
from projects.alphahunter.broker.broker_redaction import redact
from projects.alphahunter.branding.brand import PRODUCT_BRAND

from .etrade_auth_flow import run_auth_flow
from .etrade_config import credentials_from_env, load_etrade_config
from .etrade_market_data import run_quote
from .etrade_oauth_callback_server import new_oauth_flow_id, wait_for_oauth_verifier
from .etrade_token_store import load_token

OUT = Path("projects/alphahunter/output/broker/etrade/auth")
NY = ZoneInfo("America/New_York")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Qavorel E*TRADE daily reauthorization assistant")
    parser.add_argument("--production", action="store_true")
    parser.add_argument("--sandbox", action="store_true")
    parser.add_argument("--verifier")
    parser.add_argument("--use-local-callback", action="store_true")
    parser.add_argument("--callback-port", type=int, default=8765)
    parser.add_argument("--timeout-seconds", type=int, default=180)
    parser.add_argument("--config")
    args = parser.parse_args(argv)
    environment = "production" if args.production or not args.sandbox else "sandbox"
    payload = run_reauth_assistant(
        environment=environment,
        verifier=args.verifier,
        use_local_callback=bool(args.use_local_callback),
        callback_port=int(args.callback_port or 8765),
        timeout_seconds=int(args.timeout_seconds or 180),
        config_path=args.config,
    )
    print(_status_line(payload))
    return 0 if payload.get("status") not in {"failed", "blocked"} else 2


def run_reauth_assistant(
    *,
    environment: str = "production",
    verifier: str | None = None,
    use_local_callback: bool = False,
    callback_port: int = 8765,
    timeout_seconds: int = 180,
    config_path: str | None = None,
) -> dict[str, Any]:
    env = "production" if str(environment).lower() == "production" else "sandbox"
    loaded_env = load_dotenv_for_smart_profile()
    cfg = load_etrade_config(config_path)
    cfg["environment"] = env
    cfg["enabled"] = True
    cfg["allow_read_only"] = True
    cfg["allow_live_place"] = False
    creds = credentials_from_env(env)
    token = load_token(config=cfg)
    info = _token_info(token, env)
    payload: dict[str, Any] = {
        "generated_at": _now(),
        "profile": f"broker-reauth-{env}",
        "environment": env,
        "env_files_loaded": loaded_env,
        "credentials_present": bool(creds.get("consumer_key") and creds.get("consumer_secret")),
        "token_status_before": info,
        "status": "blocked",
        "manual_verifier_required": False,
        "production_place_called": False,
        "live_order_placed": False,
        "warnings": [],
        "errors": [],
        "next_command": None,
    }
    write_audit_event(f"{env}_reauth_started" if env == "production" else "sandbox_reauth_started", environment=env, status="started")
    if not payload["credentials_present"]:
        payload["errors"].append(f"E*TRADE {env} consumer key/secret are missing.")
        payload["next_command"] = f"Configure E*TRADE {env} credentials in .env."
        _write_outputs(payload)
        return payload

    if verifier:
        auth = run_auth_flow(cfg, login=True, verifier=verifier)
        payload["oauth_exchange"] = _safe_auth_result(auth)
        payload["status"] = "completed" if auth.get("status") == "authenticated" else "failed"
    elif token and info.get("same_day") and info.get("access_token"):
        auth = run_auth_flow(cfg, renew=True)
        payload["renew_result"] = _safe_auth_result(auth)
        payload["status"] = "completed" if auth.get("status") == "succeeded" else "failed"
        write_audit_event(f"{env}_reauth_renew_succeeded" if auth.get("status") == "succeeded" else f"{env}_reauth_renew_failed", environment=env, status=str(auth.get("status")))
    else:
        auth = run_auth_flow(cfg, login=True)
        payload["oauth_login"] = _safe_auth_result(auth)
        payload["manual_verifier_required"] = True
        payload["status"] = "awaiting_verifier"
        payload["authorization_url_redacted"] = auth.get("authorization_url_redacted")
        payload["_authorization_url_private"] = auth.get("_authorization_url_private")
        payload["next_command"] = f"python3 -m projects.alphahunter.automation.run_premarket --smart-profile broker-reauth-production --broker-verifier CODE" if env == "production" else "python3 -m projects.alphahunter.broker.etrade.etrade_reauth_assistant --sandbox --verifier CODE"
        write_audit_event(f"{env}_reauth_manual_required", environment=env, status="awaiting_verifier")
        if use_local_callback:
            flow_id = new_oauth_flow_id()
            payload["oauth_flow_id"] = flow_id
            payload["oauth_callback_url"] = f"http://127.0.0.1:{int(callback_port)}/callback?flow_id={flow_id}"
            callback = wait_for_oauth_verifier(port=callback_port, timeout_seconds=timeout_seconds, flow_id=flow_id)
            payload["callback_status"] = {key: value for key, value in callback.items() if key != "verifier"}
            if callback.get("status") == "captured" and callback.get("verifier"):
                auth = run_auth_flow(cfg, login=True, verifier=str(callback["verifier"]))
                payload["oauth_exchange"] = _safe_auth_result(auth)
                payload["manual_verifier_required"] = False
                payload["status"] = "completed" if auth.get("status") == "authenticated" else "failed"

    token_after = load_token(config=cfg)
    payload["token_status_after"] = _token_info(token_after, env)
    if payload["status"] == "completed":
        quote = run_quote(["AAPL"], config=cfg, detail_flag="ALL", require_earnings_date=True, batch_size=1)
        payload["quote_smoke_test"] = redact(quote)
        if quote.get("status") != "succeeded":
            payload["warnings"].append("OAuth completed, but quote smoke test did not succeed.")
        write_audit_event(f"{env}_reauth_completed", environment=env, status="succeeded")
    _write_outputs(payload)
    return payload


def _token_info(token: Any, expected_environment: str) -> dict[str, Any]:
    if not token:
        return {"present": False, "expected_environment": expected_environment, "reauth_required": True}
    issued_at = _parse_time(getattr(token, "issued_at", None))
    now_et = datetime.now(NY)
    issued_et = issued_at.astimezone(NY) if issued_at else None
    expired_midnight = bool(issued_et and issued_et.date() < now_et.date())
    return {
        "present": True,
        "environment": getattr(token, "environment", None),
        "token_type": getattr(token, "token_type", "access_token"),
        "expected_environment": expected_environment,
        "environment_matches": getattr(token, "environment", None) == expected_environment,
        "access_token": getattr(token, "token_type", "access_token") == "access_token",
        "same_day": bool(issued_et and issued_et.date() == now_et.date()),
        "expired_midnight": expired_midnight,
        "reauth_required": expired_midnight or getattr(token, "environment", None) != expected_environment or getattr(token, "token_type", "access_token") != "access_token",
    }


def _parse_time(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def _safe_auth_result(payload: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in redact(payload).items() if not str(key).startswith("_")}


def _write_outputs(payload: dict[str, Any]) -> dict[str, str]:
    OUT.mkdir(parents=True, exist_ok=True)
    safe = {key: value for key, value in redact(payload).items() if not str(key).startswith("_")}
    json_path = OUT / "latest_reauth_status.json"
    html_path = OUT / "latest_reauth_status.html"
    json_path.write_text(json.dumps(safe, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    html_path.write_text(_render_html(safe), encoding="utf-8")
    payload["output_paths"] = {"reauth_json": str(json_path), "reauth_html": str(html_path)}
    return payload["output_paths"]


def _render_html(payload: dict[str, Any]) -> str:
    rows = "".join(
        f"<tr><th>{html.escape(str(key))}</th><td><pre>{html.escape(json.dumps(value, indent=2, sort_keys=True) if isinstance(value, (dict, list)) else str(value))}</pre></td></tr>"
        for key, value in payload.items()
    )
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>{html.escape(PRODUCT_BRAND)} E*TRADE Reauth</title>"
        "<style>body{font-family:Arial,sans-serif;color:#111827;margin:28px}table{border-collapse:collapse;width:100%}th,td{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left;vertical-align:top}pre{white-space:pre-wrap;margin:0}</style>"
        f"</head><body><h1>{html.escape(PRODUCT_BRAND)} E*TRADE Reauth</h1><p>No production place endpoint was called.</p><table>{rows}</table></body></html>"
    )


def _status_line(payload: dict[str, Any]) -> str:
    line = f"E*TRADE {payload.get('environment')} reauth: {payload.get('status')}"
    if payload.get("manual_verifier_required"):
        line += "\nManual verifier required. Use the next command after authorizing in E*TRADE."
    if payload.get("_authorization_url_private"):
        line += f"\nAuthorization URL: {payload.get('_authorization_url_private')}"
    if payload.get("next_command"):
        line += f"\nNext: {payload.get('next_command')}"
    return line


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


if __name__ == "__main__":
    raise SystemExit(main())
