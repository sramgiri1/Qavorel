"""Secure E*TRADE accountIdKey selection and preflight resolution."""

from __future__ import annotations

import html
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import PREVIEW_DESK_NAME
from projects.alphahunter.branding.brand_assets import data_uri_img_tag, favicon_data_uri
from projects.alphahunter.broker.broker_errors import BrokerSafetyError

from .etrade_config import credentials_from_env

ACCOUNT_SELECTION_SECURE_PATH = Path("projects/alphahunter/output/broker/etrade/auth/latest_account_selection.secure.json")
ACCOUNT_SELECTION_HTML_PATH = Path("projects/alphahunter/output/broker/etrade/auth/latest_account_selection.html")
PRODUCTION_ACCOUNT_SELECTION_SECURE_PATH = Path("projects/alphahunter/output/broker/etrade/auth/latest_production_account_selection.secure.json")
PRODUCTION_ACCOUNT_SELECTION_HTML_PATH = Path("projects/alphahunter/output/broker/etrade/auth/latest_production_account_selection.html")

MISSING_ACCOUNT_ID_KEY_MESSAGE = (
    "Missing E*TRADE accountIdKey.\n\n"
    "Run:\n"
    "python3 -m projects.alphahunter.broker.etrade.etrade_accounts --sandbox --discover-account-id-key\n\n"
    "If using env vars, set:\n"
    "QAVOREL_ETRADE_ACCOUNT_ID_KEY=<accountIdKey>"
)


def resolve_account_id_key(
    *,
    explicit_account_id_key: str | None = None,
    environment: str = "sandbox",
    required: bool = True,
    selection_path: str | Path | None = None,
) -> str | None:
    if explicit_account_id_key:
        return explicit_account_id_key
    creds = credentials_from_env(environment)
    if creds.get("account_id_key"):
        return str(creds["account_id_key"])
    selected = load_account_selection(selection_path or selection_secure_path(environment))
    if selected and selected.get("account_id_key"):
        selected_environment = selected.get("environment")
        if not selected_environment or selected_environment == environment:
            return str(selected["account_id_key"])
    if required:
        raise BrokerSafetyError(MISSING_ACCOUNT_ID_KEY_MESSAGE)
    return None


def selection_secure_path(environment: str = "sandbox") -> Path:
    return PRODUCTION_ACCOUNT_SELECTION_SECURE_PATH if str(environment).lower() == "production" else ACCOUNT_SELECTION_SECURE_PATH


def selection_html_path(environment: str = "sandbox") -> Path:
    return PRODUCTION_ACCOUNT_SELECTION_HTML_PATH if str(environment).lower() == "production" else ACCOUNT_SELECTION_HTML_PATH


def load_account_selection(path: str | Path | None = None, *, environment: str = "sandbox") -> dict[str, Any] | None:
    selection_path = Path(path) if path else selection_secure_path(environment)
    if not selection_path.exists():
        return None
    try:
        payload = json.loads(selection_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    return payload if isinstance(payload, dict) else None


def write_account_selection(account: dict[str, Any], *, environment: str, source: str = "list_accounts") -> dict[str, str]:
    secure_path = selection_secure_path(environment)
    html_path = selection_html_path(environment)
    secure_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": _utc_now(),
        "broker": "etrade",
        "environment": environment,
        "account_index": account.get("account_index"),
        "account_id": account.get("account_id"),
        "account_id_key": account.get("account_id_key"),
        "account_type": account.get("account_type"),
        "account_mode": account.get("account_mode"),
        "source": source,
    }
    secure_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    _chmod_600(secure_path)
    write_account_selection_html(payload)
    return {"selection_secure_json": str(secure_path), "selection_html": str(html_path)}


def write_account_selection_html(selection: dict[str, Any]) -> None:
    environment = str(selection.get("environment") or "sandbox")
    html_path = selection_html_path(environment)
    html_path.parent.mkdir(parents=True, exist_ok=True)
    display = {
        "generated_at": selection.get("generated_at"),
        "broker": selection.get("broker"),
        "environment": selection.get("environment"),
        "account_index": selection.get("account_index"),
        "account_id": _mask_account_id(selection.get("account_id")),
        "account_id_key_present": bool(selection.get("account_id_key")),
        "account_id_key_preview": _preview_key(selection.get("account_id_key")),
        "account_type": selection.get("account_type"),
        "account_mode": selection.get("account_mode"),
        "source": selection.get("source"),
    }
    rows = "".join(f"<tr><th>{html.escape(str(key))}</th><td>{html.escape(str(value))}</td></tr>" for key, value in display.items())
    html_path.write_text(
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>{html.escape(PREVIEW_DESK_NAME)} E*TRADE Account Selection</title>"
        f"<link rel='icon' href='{favicon_data_uri()}'>"
        "<style>body{font-family:Arial,sans-serif;color:#111827;margin:28px}.brand{display:flex;gap:10px;align-items:center}.brand img{width:48px;height:auto}table{border-collapse:collapse;width:100%}th,td{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left}</style>"
        "</head><body>"
        f"<div class='brand'>{data_uri_img_tag('icon_mark', width=48)}<h1>{html.escape(PREVIEW_DESK_NAME)} E*TRADE Account Selection</h1></div><table>{rows}</table></body></html>",
        encoding="utf-8",
    )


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
