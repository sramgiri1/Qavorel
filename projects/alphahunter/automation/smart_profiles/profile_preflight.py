"""Smart-profile preflight and doctor reports."""

from __future__ import annotations

import html
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from projects.alphahunter.broker.broker_redaction import redact
from projects.alphahunter.broker.etrade.etrade_account_selection import resolve_account_id_key, selection_secure_path
from projects.alphahunter.broker.etrade.etrade_config import credentials_from_env, load_etrade_config
from projects.alphahunter.broker.etrade.etrade_token_store import load_token
from projects.alphahunter.branding.brand import PRODUCT_BRAND

from .profile_recovery import attempt_etrade_token_renew
from .profile_resolver import load_dotenv_for_smart_profile

OUT = Path("projects/alphahunter/output/automation/smart_profiles")
NY = ZoneInfo("America/New_York")


def run_profile_preflight(
    *,
    profile_name: str,
    execution_mode: str,
    auto_recover: bool = True,
) -> dict[str, Any]:
    loaded_env = load_dotenv_for_smart_profile()
    payload: dict[str, Any] = {
        "generated_at": _now(),
        "profile": profile_name,
        "execution_mode": execution_mode,
        "env_files_loaded": loaded_env,
        "status": "passed",
        "checks": [],
        "warnings": [],
        "errors": [],
        "next_commands": [],
        "recoveries": [],
        "broker_call_occurred": False,
        "preview_occurred": False,
        "place_occurred": False,
    }
    _ensure_output_dirs(payload)
    if execution_mode == "production_preview":
        _check_production_preview(payload, auto_recover=auto_recover)
    elif execution_mode in {"sandbox_preview", "sandbox_place"}:
        _check_sandbox(payload)
    _check_news_provider(payload)
    _check_marketaux_capability(payload)
    if payload["errors"]:
        payload["status"] = "failed"
    write_profile_preflight(payload)
    return payload


def run_profile_doctor() -> dict[str, Any]:
    loaded_env = load_dotenv_for_smart_profile()
    payload: dict[str, Any] = {
        "generated_at": _now(),
        "status": "completed",
        "env_files_loaded": loaded_env,
        "checks": [],
        "warnings": [],
        "errors": [],
        "remediation_commands": [],
    }
    _doctor_etrade(payload, "sandbox")
    _doctor_etrade(payload, "production")
    _doctor_providers(payload)
    _doctor_paths(payload)
    _doctor_registry(payload)
    write_profile_doctor(payload)
    return payload


def write_profile_preflight(payload: dict[str, Any]) -> dict[str, str]:
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "latest_profile_preflight.json"
    html_path = OUT / "latest_profile_preflight.html"
    safe = redact(payload)
    path.write_text(json.dumps(safe, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    html_path.write_text(_render_table_html("Smart Profile Preflight", safe), encoding="utf-8")
    return {"profile_preflight_json": str(path), "profile_preflight_html": str(html_path)}


def write_profile_doctor(payload: dict[str, Any]) -> dict[str, str]:
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "latest_profile_doctor.json"
    html_path = OUT / "latest_profile_doctor.html"
    safe = redact(payload)
    path.write_text(json.dumps(safe, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    html_path.write_text(_render_table_html("Smart Profile Doctor", safe), encoding="utf-8")
    return {"profile_doctor_json": str(path), "profile_doctor_html": str(html_path)}


def write_profile_failure(payload: dict[str, Any]) -> dict[str, str]:
    OUT.mkdir(parents=True, exist_ok=True)
    safe = redact(payload)
    json_path = OUT / "latest_profile_failure.json"
    html_path = OUT / "latest_profile_failure.html"
    json_path.write_text(json.dumps(safe, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    html_path.write_text(_render_table_html("Smart Profile Failure", safe), encoding="utf-8")
    return {"profile_failure_json": str(json_path), "profile_failure_html": str(html_path)}


def _check_production_preview(payload: dict[str, Any], *, auto_recover: bool) -> None:
    cfg = load_etrade_config()
    cfg["environment"] = "production"
    creds = credentials_from_env("production")
    _add_check(payload, "production_credentials", bool(creds.get("consumer_key") and creds.get("consumer_secret")))
    if not creds.get("consumer_key") or not creds.get("consumer_secret"):
        payload["errors"].append("Production E*TRADE consumer key/secret are missing.")
        _add_next_command(payload, "Set QAVOREL_ETRADE_PRODUCTION_CONSUMER_KEY and QAVOREL_ETRADE_PRODUCTION_CONSUMER_SECRET, or configure generic E*TRADE consumer credentials.")
    if cfg.get("allow_live_place"):
        payload["errors"].append("E*TRADE live place is enabled; prod-preview-1 fails closed.")
        _add_check(payload, "production_live_place_disabled", False)
    else:
        _add_check(payload, "production_live_place_disabled", True)
    token = load_token(config=cfg)
    token_info = _token_info(token, "production")
    payload["production_token_status"] = token_info
    if not token:
        payload["errors"].append("Production OAuth access token is missing.")
        _add_next_command(payload, "python3 -m projects.alphahunter.automation.run_premarket --smart-profile broker-setup-production")
    elif token.environment != "production":
        payload["errors"].append("Stored E*TRADE token is not a production token.")
        _add_next_command(payload, "python3 -m projects.alphahunter.automation.run_premarket --smart-profile broker-reauth-production")
    elif getattr(token, "token_type", "access_token") != "access_token":
        payload["errors"].append("Stored E*TRADE production token is a request token; complete verifier exchange.")
        _add_next_command(payload, "python3 -m projects.alphahunter.automation.run_premarket --smart-profile broker-reauth-production --broker-verifier CODE")
    elif token_info.get("expired_after_midnight"):
        payload["errors"].append("Production OAuth token expired after midnight ET.")
        _add_next_command(payload, "python3 -m projects.alphahunter.automation.run_premarket --smart-profile broker-reauth-production")
    elif auto_recover and token_info.get("same_day"):
        recover = attempt_etrade_token_renew({**cfg, "allow_live_place": False})
        payload["recoveries"].append({"type": "production_token_renew", **recover})
        payload["broker_call_occurred"] = bool(recover.get("attempted"))
        if recover.get("status") not in {"succeeded"}:
            payload["warnings"].append("Production token renew was attempted but did not succeed; existing same-day token will still be used if valid.")
    try:
        key = resolve_account_id_key(environment="production", required=True)
        payload["production_account_id_key_status"] = {"present": True, "source": _account_key_source("production")}
        _add_check(payload, "production_account_id_key", bool(key))
    except Exception as exc:
        payload["production_account_id_key_status"] = {"present": False, "source": "missing"}
        payload["errors"].append(f"Production accountIdKey missing: {exc}")
        _add_next_command(payload, "python3 -m projects.alphahunter.broker.etrade.etrade_accounts --production --discover-account-id-key")


def _check_sandbox(payload: dict[str, Any]) -> None:
    cfg = load_etrade_config()
    cfg["environment"] = "sandbox"
    creds = credentials_from_env("sandbox")
    _add_check(payload, "sandbox_credentials", bool(creds.get("consumer_key") and creds.get("consumer_secret")))
    token = load_token(config=cfg)
    payload["sandbox_token_status"] = _token_info(token, "sandbox")
    if not token or token.environment != "sandbox":
        payload["warnings"].append("Sandbox OAuth token is missing or not sandbox; sandbox broker calls will fail closed.")
    try:
        key = resolve_account_id_key(environment="sandbox", required=False)
        payload["sandbox_account_id_key_status"] = {"present": bool(key), "source": _account_key_source("sandbox")}
    except Exception:
        payload["sandbox_account_id_key_status"] = {"present": False, "source": "missing"}


def _check_news_provider(payload: dict[str, Any]) -> None:
    finnhub = bool(os.environ.get("QAVOREL_FINNHUB_API_KEY") or os.environ.get("FINNHUB_API_KEY"))
    marketaux = bool(os.environ.get("QAVOREL_MARKETAUX_API_KEY") or os.environ.get("MARKETAUX_API_KEY"))
    payload["news_provider_status"] = {"finnhub_key_present": finnhub, "marketaux_key_present": marketaux}
    if not finnhub and not marketaux:
        payload["warnings"].append("No live news provider key found; sandbox/prod-preview eligibility may be blocked by news gate.")


def _check_marketaux_capability(payload: dict[str, Any]) -> None:
    path = Path("projects/alphahunter/output/nightly/news_catalysts/marketaux/latest_marketaux_capabilities.json")
    if not path.exists():
        payload["marketaux_capability"] = {"status": "unknown", "path": str(path)}
        return
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        payload["marketaux_capability"] = {"status": "invalid", "path": str(path)}
        return
    mode = data.get("recommended_mode")
    payload["marketaux_capability"] = {"status": mode or "unknown", "last_probe_status": data.get("last_probe_status")}
    if mode == "fallback_only":
        payload["warnings"].append("Marketaux capability is fallback_only; Qavorel will skip runtime Marketaux calls and route to Finnhub/cache when available.")


def _ensure_output_dirs(payload: dict[str, Any]) -> None:
    for path in (
        OUT,
        Path("projects/alphahunter/output/trading/production_preview"),
        Path("projects/alphahunter/output/trading/audit"),
    ):
        try:
            path.mkdir(parents=True, exist_ok=True)
            _add_check(payload, f"output_dir:{path}", True)
        except Exception as exc:
            _add_check(payload, f"output_dir:{path}", False)
            payload["errors"].append(f"Cannot create output directory {path}: {exc}")


def _doctor_etrade(payload: dict[str, Any], environment: str) -> None:
    cfg = load_etrade_config()
    cfg["environment"] = environment
    creds = credentials_from_env(environment)
    token = load_token(config=cfg)
    selection_path = selection_secure_path(environment)
    status = {
        "environment": environment,
        "credentials_present": bool(creds.get("consumer_key") and creds.get("consumer_secret")),
        "token_status": _token_info(token, environment),
        "account_selection_file": str(selection_path),
        "account_selection_exists": selection_path.exists(),
        "production_place_disabled": not bool(cfg.get("allow_live_place")) if environment == "production" else None,
        "live_trading_locked": True if environment == "production" else None,
    }
    payload["checks"].append({"name": f"etrade_{environment}", "passed": status["credentials_present"], "details": status})
    if environment == "production":
        if not status["credentials_present"]:
            payload["warnings"].append("Production E*TRADE consumer key/secret are missing.")
            payload["remediation_commands"].append("python3 -m projects.alphahunter.automation.run_premarket --smart-profile broker-setup-production")
        if not status["token_status"].get("present"):
            payload["warnings"].append("Production OAuth token is missing.")
            payload["remediation_commands"].append("python3 -m projects.alphahunter.automation.run_premarket --smart-profile broker-setup-production")
    if environment == "production" and status["token_status"].get("expired_after_midnight"):
        payload["warnings"].append("Production OAuth token expired after midnight ET.")
        payload["remediation_commands"].append("python3 -m projects.alphahunter.automation.run_premarket --smart-profile broker-reauth-production")
    if environment == "production" and not selection_path.exists():
        payload["warnings"].append("Production accountIdKey selection is missing.")
        payload["remediation_commands"].append("python3 -m projects.alphahunter.broker.etrade.etrade_accounts --production --discover-account-id-key")


def _doctor_providers(payload: dict[str, Any]) -> None:
    payload["checks"].append({"name": "fmp_key", "passed": bool(os.environ.get("QAVOREL_FMP_API_KEY") or os.environ.get("FMP_API_KEY"))})
    finnhub = bool(os.environ.get("QAVOREL_FINNHUB_API_KEY") or os.environ.get("FINNHUB_API_KEY"))
    payload["checks"].append({"name": "finnhub_key", "passed": finnhub})
    if not finnhub:
        payload["remediation_commands"].append("Set QAVOREL_FINNHUB_API_KEY=...")
    _check_marketaux_capability(payload)
    payload["checks"].append({"name": "yfinance_fallback", "passed": True, "details": "yfinance is attempted dynamically when quote provider fallback is needed"})
    payload["checks"].append({"name": "nasdaq_earnings_source", "passed": True, "details": "checked during earnings mode/provider verification"})


def _doctor_paths(payload: dict[str, Any]) -> None:
    for path in (OUT, Path("projects/alphahunter/output/trading/production_preview")):
        payload["checks"].append({"name": f"path:{path}", "passed": path.exists() or path.parent.exists()})


def _doctor_registry(payload: dict[str, Any]) -> None:
    from .profile_registry import profile_names

    payload["smart_profiles"] = profile_names()
    payload["checks"].append({"name": "smart_profile_registry", "passed": "prod-preview-1" in payload["smart_profiles"]})


def _token_info(token: Any, expected_environment: str) -> dict[str, Any]:
    if not token:
        return {"present": False, "expected_environment": expected_environment}
    issued_at = _parse_time(getattr(token, "issued_at", None))
    now_et = datetime.now(NY)
    issued_et = issued_at.astimezone(NY) if issued_at else None
    return {
        "present": True,
        "environment": getattr(token, "environment", None),
        "token_type": getattr(token, "token_type", "access_token"),
        "expected_environment": expected_environment,
        "environment_matches": getattr(token, "environment", None) == expected_environment,
        "access_token": getattr(token, "token_type", "access_token") == "access_token",
        "issued_at": getattr(token, "issued_at", None),
        "same_day": bool(issued_et and issued_et.date() == now_et.date()),
        "expired_after_midnight": bool(issued_et and issued_et.date() < now_et.date()),
    }


def _account_key_source(environment: str) -> str:
    if environment == "production" and (
        os.environ.get("QAVOREL_ETRADE_PRODUCTION_ACCOUNT_ID_KEY") or os.environ.get("ALPHAHUNTER_ETRADE_PRODUCTION_ACCOUNT_ID_KEY")
    ):
        return "production_env"
    if environment == "sandbox" and (
        os.environ.get("QAVOREL_ETRADE_SANDBOX_ACCOUNT_ID_KEY") or os.environ.get("ALPHAHUNTER_ETRADE_SANDBOX_ACCOUNT_ID_KEY")
    ):
        return "sandbox_env"
    if environment == "sandbox" and (os.environ.get("QAVOREL_ETRADE_ACCOUNT_ID_KEY") or os.environ.get("ALPHAHUNTER_ETRADE_ACCOUNT_ID_KEY")):
        return "generic_env"
    return str(selection_secure_path(environment))


def _parse_time(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        text = str(value).replace("Z", "+00:00")
        parsed = datetime.fromisoformat(text)
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def _add_check(payload: dict[str, Any], name: str, passed: bool, details: Any | None = None) -> None:
    payload.setdefault("checks", []).append({"name": name, "passed": bool(passed), "details": details})


def _add_next_command(payload: dict[str, Any], command: str) -> None:
    payload.setdefault("next_commands", [])
    if command not in payload["next_commands"]:
        payload["next_commands"].append(command)
    payload.setdefault("next_command", command)


def _render_table_html(title: str, payload: dict[str, Any]) -> str:
    rows = "".join(
        f"<tr><th>{html.escape(str(key))}</th><td><pre>{html.escape(json.dumps(value, indent=2, sort_keys=True) if isinstance(value, (dict, list)) else str(value))}</pre></td></tr>"
        for key, value in payload.items()
    )
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>{html.escape(PRODUCT_BRAND)} {html.escape(title)}</title>"
        "<style>body{font-family:Arial,sans-serif;color:#111827;margin:28px}table{border-collapse:collapse;width:100%}th,td{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left;vertical-align:top}pre{white-space:pre-wrap;margin:0}</style>"
        f"</head><body><h1>{html.escape(PRODUCT_BRAND)} {html.escape(title)}</h1><table>{rows}</table></body></html>"
    )


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
