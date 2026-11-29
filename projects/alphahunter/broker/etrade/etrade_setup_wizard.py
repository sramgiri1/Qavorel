"""Guided production E*TRADE setup for Qavorel smart profiles."""

from __future__ import annotations

import argparse
import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.automation.smart_profiles.profile_resolver import load_dotenv_for_smart_profile
from projects.alphahunter.broker.broker_audit import write_audit_event
from projects.alphahunter.broker.broker_redaction import redact
from projects.alphahunter.branding.brand import PRODUCT_BRAND

from .etrade_accounts import run_list_accounts
from .etrade_auth_flow import run_auth_flow
from .etrade_config import credentials_from_env, load_etrade_config
from .etrade_market_data import run_quote
from .etrade_token_store import load_token

OUT = Path("projects/alphahunter/output/broker/etrade/setup")
NEXT_PROD_PREVIEW_COMMAND = "python3 -m projects.alphahunter.automation.run_premarket --smart-profile prod-preview-1 --confirm-production-preview"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Qavorel E*TRADE production setup wizard")
    parser.add_argument("--production", action="store_true", help="Run production setup. Sandbox setup is not changed by this wizard.")
    parser.add_argument("--verifier", help="OAuth verifier from E*TRADE authorization flow.")
    parser.add_argument("--select-account-index", type=int)
    parser.add_argument("--include-preview-smoke-test", action="store_true")
    parser.add_argument("--config")
    args = parser.parse_args(argv)
    payload = run_production_setup_wizard(
        verifier=args.verifier,
        select_account_index=args.select_account_index,
        include_preview_smoke_test=bool(args.include_preview_smoke_test),
        config_path=args.config,
    )
    print(_status_line(payload))
    return 0 if payload.get("status") not in {"failed", "blocked"} else 2


def run_production_setup_wizard(
    *,
    verifier: str | None = None,
    select_account_index: int | None = None,
    include_preview_smoke_test: bool = False,
    config_path: str | None = None,
) -> dict[str, Any]:
    loaded_env = load_dotenv_for_smart_profile()
    cfg = _production_config(config_path)
    creds = credentials_from_env("production")
    token = load_token(config=cfg)
    payload: dict[str, Any] = {
        "generated_at": _now(),
        "profile": "broker-setup-production",
        "environment": "production",
        "env_files_loaded": loaded_env,
        "credentials_present": bool(creds.get("consumer_key") and creds.get("consumer_secret")),
        "token_present_before": token is not None,
        "account_discovery_attempted": False,
        "quote_smoke_test_attempted": False,
        "preview_smoke_test_attempted": False,
        "production_place_called": False,
        "live_order_placed": False,
        "next_command": NEXT_PROD_PREVIEW_COMMAND,
        "setup_note": "Production setup does not run an order preview by default. Run prod-preview-drill-1 to validate production preview.",
        "warnings": [],
        "errors": [],
        "steps": [],
        "status": "blocked",
    }
    write_audit_event("production_setup_started", environment="production", status="started")
    if not payload["credentials_present"]:
        payload["status"] = "blocked"
        payload["errors"].append("Production E*TRADE consumer key/secret are missing.")
        payload["next_command"] = "Set QAVOREL_ETRADE_PRODUCTION_CONSUMER_KEY and QAVOREL_ETRADE_PRODUCTION_CONSUMER_SECRET, then rerun broker-setup-production."
        _write_outputs(payload)
        return payload

    if verifier:
        write_audit_event("production_oauth_login_started", environment="production", status="verifier_exchange")
        auth = run_auth_flow(cfg, login=True, verifier=verifier)
        payload["oauth_exchange"] = _safe_auth_result(auth)
        payload["steps"].append({"name": "oauth_verifier_exchange", "status": auth.get("status")})
        if auth.get("status") == "authenticated":
            write_audit_event("production_oauth_access_token_saved", environment="production", status="succeeded")
    elif token is None:
        write_audit_event("production_oauth_login_started", environment="production", status="awaiting_verifier")
        auth = run_auth_flow(cfg, login=True)
        payload["oauth_login"] = _safe_auth_result(auth)
        payload["steps"].append({"name": "oauth_login_started", "status": auth.get("status")})
        payload["status"] = "awaiting_verifier"
        payload["authorization_url_redacted"] = auth.get("authorization_url_redacted")
        payload["_authorization_url_private"] = auth.get("_authorization_url_private")
        payload["next_command"] = "python3 -m projects.alphahunter.automation.run_premarket --smart-profile broker-setup-production --broker-verifier CODE"
        _write_outputs(payload)
        return payload

    token = load_token(config=cfg)
    payload["token_present_after"] = token is not None
    if token is None or token.environment != "production" or getattr(token, "token_type", "access_token") != "access_token":
        payload["status"] = "blocked"
        payload["errors"].append("Production OAuth access token is missing, incomplete, or not a production token.")
        payload["next_command"] = "python3 -m projects.alphahunter.automation.run_premarket --smart-profile broker-reauth-production"
        _write_outputs(payload)
        return payload

    payload["account_discovery_attempted"] = True
    accounts = run_list_accounts(
        config=cfg,
        requested_format="json",
        save_raw=True,
        save_secure=True,
        discover_account_id_key=True,
        select_account_index=select_account_index,
    )
    payload["account_discovery"] = redact(accounts)
    payload["steps"].append({"name": "production_account_discovery", "status": accounts.get("status")})
    if accounts.get("status") == "succeeded" and accounts.get("account_id_key_present"):
        write_audit_event("production_account_selection_saved", environment="production", status="succeeded")
    else:
        payload["warnings"].append(str(accounts.get("message") or "Production accountIdKey discovery did not complete."))

    payload["quote_smoke_test_attempted"] = True
    quote = run_quote(["AAPL"], config=cfg, detail_flag="ALL", require_earnings_date=True, batch_size=1)
    payload["quote_smoke_test"] = redact(quote)
    payload["steps"].append({"name": "production_quote_smoke_test", "status": quote.get("status")})
    write_audit_event(
        "production_quote_smoke_test_succeeded" if quote.get("status") == "succeeded" else "production_quote_smoke_test_failed",
        environment="production",
        status="succeeded" if quote.get("status") == "succeeded" else "failed",
    )

    if include_preview_smoke_test:
        payload["preview_smoke_test_attempted"] = True
        try:
            from projects.alphahunter.trading.production_preview_pipeline import run_production_preview_pipeline

            preview = run_production_preview_pipeline(
                {"email": {"enabled": False}},
                source="latest-ready-now",
                max_candidates=1,
                quantity=1,
                send_email=False,
            )
            payload["preview_smoke_test"] = redact(preview)
            payload["steps"].append({"name": "production_preview_smoke_test", "status": preview.get("status")})
            if preview.get("status") not in {"completed", "dry_run"}:
                payload["warnings"].append("Production preview smoke test did not complete; use prod-preview-1 after setup is complete.")
        except Exception as exc:
            payload["warnings"].append(f"Production preview smoke test failed safely: {type(exc).__name__}: {exc}")

    payload["status"] = "completed" if quote.get("status") == "succeeded" and accounts.get("status") == "succeeded" else "completed_with_warnings"
    _write_outputs(payload)
    return payload


def _production_config(config_path: str | None = None) -> dict[str, Any]:
    cfg = load_etrade_config(config_path)
    cfg["environment"] = "production"
    cfg["enabled"] = True
    cfg["allow_read_only"] = True
    cfg["allow_sandbox_preview"] = False
    cfg["allow_sandbox_place"] = False
    cfg["allow_production_preview"] = False
    cfg["allow_live_place"] = False
    return cfg


def _safe_auth_result(payload: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in redact(payload).items() if not str(key).startswith("_")}


def _write_outputs(payload: dict[str, Any]) -> dict[str, str]:
    OUT.mkdir(parents=True, exist_ok=True)
    safe = {key: value for key, value in redact(payload).items() if not str(key).startswith("_")}
    json_path = OUT / "latest_production_setup.json"
    html_path = OUT / "latest_production_setup.html"
    json_path.write_text(json.dumps(safe, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    html_path.write_text(_render_html("E*TRADE Production Setup", safe), encoding="utf-8")
    payload["output_paths"] = {"production_setup_json": str(json_path), "production_setup_html": str(html_path)}
    return payload["output_paths"]


def _render_html(title: str, payload: dict[str, Any]) -> str:
    rows = "".join(
        f"<tr><th>{html.escape(str(key))}</th><td><pre>{html.escape(json.dumps(value, indent=2, sort_keys=True) if isinstance(value, (dict, list)) else str(value))}</pre></td></tr>"
        for key, value in payload.items()
    )
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>{html.escape(PRODUCT_BRAND)} {html.escape(title)}</title>"
        "<style>body{font-family:Arial,sans-serif;color:#111827;margin:28px}table{border-collapse:collapse;width:100%}th,td{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left;vertical-align:top}pre{white-space:pre-wrap;margin:0}</style>"
        f"</head><body><h1>{html.escape(PRODUCT_BRAND)} {html.escape(title)}</h1><p>No production place endpoint was called.</p><table>{rows}</table></body></html>"
    )


def _status_line(payload: dict[str, Any]) -> str:
    line = f"Production setup: {payload.get('status')}"
    if payload.get("_authorization_url_private"):
        line += f"\nAuthorization URL: {payload.get('_authorization_url_private')}"
    elif payload.get("authorization_url_redacted"):
        line += "\nAuthorization URL was generated; report stores only the redacted URL."
    if payload.get("next_command"):
        line += f"\nNext: {payload.get('next_command')}"
    return line


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


if __name__ == "__main__":
    raise SystemExit(main())
