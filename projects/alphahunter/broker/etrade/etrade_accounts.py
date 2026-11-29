"""E*TRADE account endpoints and safe account-list CLI."""

from __future__ import annotations

import argparse
import html
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import PREVIEW_DESK_NAME
from projects.alphahunter.branding.brand_assets import data_uri_img_tag, favicon_data_uri
from projects.alphahunter.broker.broker_errors import BrokerSafetyError

from .etrade_account_normalizer import normalize_accounts_response
from .etrade_account_selection import MISSING_ACCOUNT_ID_KEY_MESSAGE
from .etrade_account_selection import selection_html_path, selection_secure_path, write_account_selection
from .etrade_config import credentials_from_env, load_etrade_config
from .etrade_http import ETradeHttpClient
from .etrade_token_store import load_token

OUT = Path("projects/alphahunter/output/broker/etrade")
ACCOUNTS_OUT = OUT / "accounts"
AUTH_OUT = OUT / "auth"
RAW_JSON = ACCOUNTS_OUT / "latest_accounts_raw.secure.json"
RAW_XML = ACCOUNTS_OUT / "latest_accounts_raw.secure.xml"
NORMALIZED_SECURE = ACCOUNTS_OUT / "latest_accounts_normalized.secure.json"
REDACTED_JSON = ACCOUNTS_OUT / "latest_accounts.redacted.json"
REDACTED_HTML = ACCOUNTS_OUT / "latest_accounts.html"
COMPAT_JSON = OUT / "latest_accounts.json"
COMPAT_HTML = OUT / "latest_accounts.html"
DIAGNOSTICS_JSON = ACCOUNTS_OUT / "account_discovery_diagnostics.json"
DIAGNOSTICS_HTML = ACCOUNTS_OUT / "account_discovery_diagnostics.html"


def _account_output_paths(environment: str) -> dict[str, Path]:
    env = str(environment or "sandbox").lower()
    if env != "production":
        return {
            "accounts_out": ACCOUNTS_OUT,
            "raw_json": RAW_JSON,
            "raw_xml": RAW_XML,
            "normalized_secure": NORMALIZED_SECURE,
            "redacted_json": REDACTED_JSON,
            "redacted_html": REDACTED_HTML,
            "compat_json": COMPAT_JSON,
            "compat_html": COMPAT_HTML,
            "diagnostics_json": DIAGNOSTICS_JSON,
            "diagnostics_html": DIAGNOSTICS_HTML,
        }
    prod_out = ACCOUNTS_OUT / "production"
    return {
        "accounts_out": prod_out,
        "raw_json": prod_out / "latest_accounts_raw.secure.json",
        "raw_xml": prod_out / "latest_accounts_raw.secure.xml",
        "normalized_secure": prod_out / "latest_accounts_normalized.secure.json",
        "redacted_json": prod_out / "latest_accounts.redacted.json",
        "redacted_html": prod_out / "latest_accounts.html",
        "compat_json": prod_out / "latest_accounts.json",
        "compat_html": prod_out / "latest_accounts.html",
        "diagnostics_json": prod_out / "account_discovery_diagnostics.json",
        "diagnostics_html": prod_out / "account_discovery_diagnostics.html",
    }


def list_accounts(client: Any) -> Any:
    return client.request("GET", "/v1/accounts/list").data


def get_open_orders(client: Any, account_id_key: str) -> Any:
    if not account_id_key:
        raise BrokerSafetyError(MISSING_ACCOUNT_ID_KEY_MESSAGE)
    return client.request("GET", f"/v1/accounts/{account_id_key}/orders").data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Native E*TRADE accounts")
    parser.add_argument("--sandbox", action="store_true", help="Use E*TRADE sandbox base URL.")
    parser.add_argument("--production", action="store_true", help="Use E*TRADE production base URL.")
    parser.add_argument("--list-accounts", action="store_true")
    parser.add_argument("--discover-account-id-key", action="store_true")
    parser.add_argument("--select-account-index", type=int)
    parser.add_argument("--format", choices=["json", "xml"], default="json")
    parser.add_argument("--save-raw", action="store_true")
    parser.add_argument("--save-secure", action="store_true")
    parser.add_argument("--config")
    args = parser.parse_args(argv)
    if not args.list_accounts and not args.discover_account_id_key:
        print("No E*TRADE account action requested.")
        return 0
    config = load_etrade_config(args.config)
    if args.production:
        config["environment"] = "production"
    elif args.sandbox:
        config["environment"] = "sandbox"
    if args.discover_account_id_key and not args.list_accounts:
        payload = discover_account_id_key(config=config, select_account_index=args.select_account_index)
    else:
        payload = run_list_accounts(
            config=config,
            requested_format=args.format,
            save_raw=args.save_raw or args.save_secure or args.list_accounts,
            save_secure=args.save_secure or args.list_accounts,
            discover_account_id_key=args.discover_account_id_key,
            select_account_index=args.select_account_index,
        )
    print(f"E*TRADE accounts: {payload.get('status')} - {payload.get('message', '')}".rstrip())
    if payload.get("account_id_key_present") is not None:
        if payload.get("account_id_key_present"):
            print("Account selection saved locally. accountIdKey present: true.")
        else:
            print("Account selection not saved. accountIdKey present: false.")
    return 0 if payload.get("status") == "succeeded" else 2


def discover_account_id_key(*, config: dict[str, Any] | None = None, select_account_index: int | None = None) -> dict[str, Any]:
    cfg = config or load_etrade_config()
    environment = str(cfg.get("environment", "sandbox"))
    normalized_path = _account_output_paths(environment)["normalized_secure"]
    if not normalized_path.exists():
        return run_list_accounts(
            config=cfg,
            save_raw=True,
            save_secure=True,
            discover_account_id_key=True,
            select_account_index=select_account_index,
        )
    normalized = json.loads(normalized_path.read_text(encoding="utf-8"))
    result = discover_account_selection(normalized, select_account_index=select_account_index, environment=environment)
    diagnostics = build_account_diagnostics(
        {"generated_at": _utc_now(), "environment": environment, "warnings": [], "errors": []},
        response_format=str(normalized.get("response_format") or "json"),
        normalized=normalized,
        secure_file_written=True,
        redacted_file_written=_account_output_paths(environment)["redacted_json"].exists(),
    )
    diagnostics["account_selection_written"] = result.get("account_id_key_present") is True
    write_account_diagnostics(diagnostics)
    return {
        "generated_at": _utc_now(),
        "broker": "etrade",
        "environment": environment,
        **result,
    }


def run_list_accounts(
    *,
    config: dict[str, Any] | None = None,
    client: Any | None = None,
    requested_format: str = "json",
    save_raw: bool = True,
    save_secure: bool = True,
    discover_account_id_key: bool = False,
    select_account_index: int | None = None,
) -> dict[str, Any]:
    cfg = config or load_etrade_config()
    creds = credentials_from_env(str(cfg.get("environment", "sandbox")))
    token = load_token(config=cfg)
    payload: dict[str, Any] = {
        "generated_at": _utc_now(),
        "broker": "etrade",
        "environment": cfg.get("environment", "sandbox"),
        "credentials_present": bool(creds.get("consumer_key") and creds.get("consumer_secret")),
        "token_present": token is not None,
        "tokens_redacted": True,
        "status": "blocked",
        "source_endpoint": "/v1/accounts/list",
        "requested_format": requested_format,
        "warnings": [],
        "errors": [],
    }
    if not payload["credentials_present"]:
        payload.update({"status": "blocked_missing_credentials", "message": "E*TRADE consumer key/secret are not configured."})
        write_account_diagnostics(payload)
        return payload
    if token is None:
        payload.update({"status": "blocked_missing_token", "message": "No stored OAuth token found. Run sandbox login and verifier exchange first."})
        write_account_diagnostics(payload)
        return payload
    if token.environment != cfg.get("environment"):
        payload["warnings"].append(f"Stored token environment is {token.environment}; requested environment is {cfg.get('environment')}.")
    if getattr(token, "token_type", "access_token") != "access_token":
        payload.update({"status": "blocked_request_token", "message": "Stored OAuth token is a request token; complete verifier exchange first."})
        write_account_diagnostics(payload)
        return payload
    active_client = client or ETradeHttpClient(cfg, token=token)
    try:
        response = active_client.request("GET", "/v1/accounts/list")
        raw_text = response.text or _json_dump(response.data)
        content_type = _content_type(response.headers)
        detected_format = _detect_format(raw_text, response.data, content_type, requested_format)
        normalized = normalize_accounts_response(
            response.data if detected_format == "json" and response.data is not None else raw_text,
            environment=str(cfg.get("environment", "sandbox")),
            response_format=detected_format,
            generated_at=str(payload["generated_at"]),
        )
        redacted_display = build_redacted_accounts_report(normalized, status="succeeded", message="Accounts loaded. Sensitive keys are stored only in secure local files.")
        diagnostics = build_account_diagnostics(
            payload,
            response=response,
            response_format=detected_format,
            normalized=normalized,
            content_type=content_type,
            secure_file_written=False,
            redacted_file_written=False,
        )
        write_accounts_outputs(
            raw_text=raw_text,
            raw_data=response.data,
            response_format=detected_format,
            normalized=normalized,
            redacted_display=redacted_display,
            diagnostics=diagnostics,
            save_raw=save_raw,
            save_secure=save_secure,
        )
        env_paths = _account_output_paths(str(cfg.get("environment", "sandbox")))
        payload.update(
            {
                "status": "succeeded",
                "message": redacted_display["message"],
                "account_count": len(normalized.get("accounts", [])),
                "account_id_key_count": normalized.get("account_id_key_count", 0),
                "secure_normalized_path": str(env_paths["normalized_secure"]) if save_secure else None,
                "redacted_report_path": str(env_paths["redacted_json"]),
            }
        )
        if discover_account_id_key:
            selection_result = discover_account_selection(normalized, select_account_index=select_account_index, environment=str(cfg.get("environment", "sandbox")))
            payload.update(selection_result)
    except Exception as exc:
        payload.update({"status": "failed", "message": "Account list request failed."})
        payload["errors"].append(f"{type(exc).__name__}: {exc}")
        write_account_diagnostics(payload)
    return payload


def discover_account_selection(normalized: dict[str, Any], *, select_account_index: int | None = None, environment: str) -> dict[str, Any]:
    accounts = [account for account in normalized.get("accounts", []) if account.get("account_id_key")]
    if not accounts:
        return {"status": "failed", "message": "No accountIdKey was found in account-list response.", "account_id_key_present": False}
    if select_account_index is None and len(accounts) > 1:
        return {
            "status": "multiple_accounts_require_selection",
            "message": "Multiple accounts contain accountIdKey; rerun with --select-account-index N.",
            "account_id_key_present": False,
            "available_account_indexes": [account.get("account_index") for account in accounts],
        }
    selected = accounts[0] if select_account_index is None else next((account for account in accounts if account.get("account_index") == select_account_index), None)
    if not selected:
        return {"status": "failed", "message": f"Selected account index {select_account_index} was not found.", "account_id_key_present": False}
    write_account_selection(selected, environment=environment, source="list_accounts")
    return {
        "status": "succeeded",
        "message": "Account selection saved locally. Sensitive keys are stored only in secure local files.",
        "account_id_key_present": True,
        "selection_secure_path": str(selection_secure_path(environment)),
        "selection_html_path": str(selection_html_path(environment)),
    }


def write_accounts_outputs(
    *,
    raw_text: str,
    raw_data: Any,
    response_format: str,
    normalized: dict[str, Any],
    redacted_display: dict[str, Any],
    diagnostics: dict[str, Any],
    save_raw: bool,
    save_secure: bool,
) -> dict[str, str]:
    environment = str(normalized.get("environment") or "sandbox")
    paths = _account_output_paths(environment)
    paths["accounts_out"].mkdir(parents=True, exist_ok=True)
    AUTH_OUT.mkdir(parents=True, exist_ok=True)
    written: dict[str, str] = {}
    if save_raw:
        if response_format == "xml":
            paths["raw_xml"].write_text(raw_text, encoding="utf-8")
            _chmod_600(paths["raw_xml"])
            written["raw_secure_xml"] = str(paths["raw_xml"])
        else:
            paths["raw_json"].write_text(_json_dump(raw_data if raw_data is not None else raw_text), encoding="utf-8")
            _chmod_600(paths["raw_json"])
            written["raw_secure_json"] = str(paths["raw_json"])
    if save_secure:
        paths["normalized_secure"].write_text(json.dumps(normalized, indent=2, sort_keys=True), encoding="utf-8")
        _chmod_600(paths["normalized_secure"])
        written["normalized_secure_json"] = str(paths["normalized_secure"])
    paths["redacted_json"].write_text(json.dumps(redacted_display, indent=2, sort_keys=True), encoding="utf-8")
    paths["compat_json"].write_text(
        json.dumps(
            {
                **redacted_display,
                "compatibility_note": "Redacted display file only. Use the environment-specific latest_accounts_normalized.secure.json for local preflight loading.",
            },
            indent=2,
            sort_keys=True,
        ),
        encoding="utf-8",
    )
    write_accounts_html(redacted_display)
    diagnostics.update({"secure_file_written": bool(save_secure), "redacted_file_written": True})
    write_account_diagnostics(diagnostics)
    written.update({"redacted_json": str(paths["redacted_json"]), "redacted_html": str(paths["redacted_html"]), "compatibility_json": str(paths["compat_json"])})
    return written


def build_redacted_accounts_report(normalized: dict[str, Any], *, status: str, message: str) -> dict[str, Any]:
    accounts = []
    for account in normalized.get("accounts", []):
        key = account.get("account_id_key")
        accounts.append(
            {
                "account_index": account.get("account_index"),
                "account_id": _mask_account_id(account.get("account_id")),
                "account_id_key_present": bool(key),
                "account_id_key_preview": _preview_key(key),
                "account_mode": account.get("account_mode"),
                "account_type": account.get("account_type"),
                "account_name": account.get("account_name"),
                "account_status": account.get("account_status"),
            }
        )
    return {
        "generated_at": normalized.get("generated_at"),
        "broker": "etrade",
        "environment": normalized.get("environment"),
        "status": status,
        "accounts": accounts,
        "message": message,
        "secure_selection_exists": selection_secure_path(str(normalized.get("environment") or "sandbox")).exists(),
        "errors": normalized.get("errors", []),
        "warnings": normalized.get("warnings", []),
    }


def write_accounts_html(payload: dict[str, Any]) -> None:
    paths = _account_output_paths(str(payload.get("environment") or "sandbox"))
    rows = "".join(
        "<tr>"
        f"<td>{html.escape(str(account.get('account_index')))}</td>"
        f"<td>{html.escape(str(account.get('account_id')))}</td>"
        f"<td>{html.escape(str(account.get('account_id_key_present')))}</td>"
        f"<td>{html.escape(str(account.get('account_id_key_preview')))}</td>"
        f"<td>{html.escape(str(account.get('account_type')))}</td>"
        f"<td>{html.escape(str(account.get('account_mode')))}</td>"
        "</tr>"
        for account in payload.get("accounts", [])
    )
    if not rows:
        rows = "<tr><td colspan='6'>No accounts found.</td></tr>"
    html_text = (
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>{html.escape(PREVIEW_DESK_NAME)} E*TRADE Accounts</title>"
        f"<link rel='icon' href='{favicon_data_uri()}'>"
        "<style>body{font-family:Arial,sans-serif;color:#111827;margin:28px}.brand{display:flex;gap:10px;align-items:center}.brand img{width:48px;height:auto}table{border-collapse:collapse;width:100%}th,td{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left;vertical-align:top}.note{padding:12px;background:#f8fafc;border:1px solid #e5e7eb;border-radius:8px;margin:14px 0}</style>"
        "</head><body>"
        f"<div class='brand'>{data_uri_img_tag('icon_mark', width=48)}<h1>{html.escape(PREVIEW_DESK_NAME)} E*TRADE Accounts</h1></div>"
        f"<div class='note'>{html.escape(str(payload.get('message')))}</div>"
        "<table><thead><tr><th>Index</th><th>Account</th><th>accountIdKey Present</th><th>accountIdKey Preview</th><th>Type</th><th>Mode</th></tr></thead>"
        f"<tbody>{rows}</tbody></table></body></html>"
    )
    paths["redacted_html"].write_text(html_text, encoding="utf-8")
    paths["compat_html"].write_text(html_text, encoding="utf-8")


def build_account_diagnostics(
    base_payload: dict[str, Any],
    *,
    response: Any | None = None,
    response_format: str | None = None,
    normalized: dict[str, Any] | None = None,
    content_type: str | None = None,
    secure_file_written: bool = False,
    redacted_file_written: bool = False,
) -> dict[str, Any]:
    accounts = normalized.get("accounts", []) if normalized else []
    return {
        "generated_at": base_payload.get("generated_at", _utc_now()),
        "broker": "etrade",
        "environment": base_payload.get("environment"),
        "endpoint_called": "/v1/accounts/list",
        "http_status": getattr(response, "status_code", None) if response else None,
        "response_content_type": content_type,
        "response_format_detected": response_format,
        "account_objects_found": len(accounts),
        "account_id_key_count": sum(1 for account in accounts if account.get("account_id_key")),
        "parser_paths_attempted": [
            "AccountListResponse.Accounts.Account",
            "AccountListResponse.Accounts[0].Account",
            "Accounts.Account",
            "accounts.account",
            "root list",
            "XML accountIdKey/accountIDKey",
        ],
        "secure_file_written": secure_file_written,
        "redacted_file_written": redacted_file_written,
        "account_selection_written": selection_secure_path(str(base_payload.get("environment") or "sandbox")).exists(),
        "errors": base_payload.get("errors", []) + (normalized.get("errors", []) if normalized else []),
        "warnings": base_payload.get("warnings", []) + (normalized.get("warnings", []) if normalized else []),
    }


def write_account_diagnostics(payload: dict[str, Any]) -> None:
    paths = _account_output_paths(str(payload.get("environment") or "sandbox"))
    paths["accounts_out"].mkdir(parents=True, exist_ok=True)
    safe_payload = _strip_sensitive_diagnostics(payload)
    paths["diagnostics_json"].write_text(json.dumps(safe_payload, indent=2, sort_keys=True), encoding="utf-8")
    rows = "".join(
        f"<tr><th>{html.escape(str(key))}</th><td><pre>{html.escape(json.dumps(value, indent=2, sort_keys=True) if isinstance(value, (dict, list)) else str(value))}</pre></td></tr>"
        for key, value in safe_payload.items()
    )
    paths["diagnostics_html"].write_text(
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>{html.escape(PREVIEW_DESK_NAME)} E*TRADE Account Discovery Diagnostics</title>"
        f"<link rel='icon' href='{favicon_data_uri()}'>"
        "<style>body{font-family:Arial,sans-serif;color:#111827;margin:28px}.brand{display:flex;gap:10px;align-items:center}.brand img{width:48px;height:auto}table{border-collapse:collapse;width:100%}th,td{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left;vertical-align:top}pre{white-space:pre-wrap;margin:0}</style>"
        "</head><body>"
        f"<div class='brand'>{data_uri_img_tag('icon_mark', width=48)}<h1>{html.escape(PREVIEW_DESK_NAME)} E*TRADE Account Discovery Diagnostics</h1></div><table>{rows}</table></body></html>",
        encoding="utf-8",
    )


def _strip_sensitive_diagnostics(payload: dict[str, Any]) -> dict[str, Any]:
    blocked = {"accounts", "account_id_key", "accountIdKey", "accountIDKey", "raw_text", "raw_data"}
    return {key: value for key, value in payload.items() if key not in blocked}


def _json_dump(value: Any) -> str:
    if isinstance(value, str):
        return value
    return json.dumps(value, indent=2, sort_keys=True)


def _detect_format(raw_text: str, data: Any, content_type: str | None, requested_format: str) -> str:
    if data is not None and not isinstance(data, str):
        return "json"
    lowered = (content_type or "").lower()
    if "xml" in lowered or raw_text.lstrip().startswith("<"):
        return "xml"
    if requested_format == "xml" and raw_text.lstrip().startswith("<"):
        return "xml"
    return "json"


def _content_type(headers: dict[str, Any] | None) -> str | None:
    for key, value in (headers or {}).items():
        if str(key).lower() == "content-type":
            return str(value)
    return None


def _mask_account_id(value: Any) -> str | None:
    if value in {None, ""}:
        return None
    text = str(value)
    return "****" + text[-4:] if len(text) > 4 else "****"


def _preview_key(value: Any) -> str | None:
    if value in {None, ""}:
        return None
    text = str(value)
    if len(text) <= 8:
        return "***"
    return f"{text[:4]}...{text[-4:]}"


def _chmod_600(path: Path) -> None:
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


if __name__ == "__main__":
    raise SystemExit(main())
