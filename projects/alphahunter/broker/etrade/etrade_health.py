"""E*TRADE broker health and read-only sync CLI."""

from __future__ import annotations

import argparse
import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import PREVIEW_DESK_NAME
from projects.alphahunter.branding.brand_assets import data_uri_img_tag, favicon_data_uri
from projects.alphahunter.broker.broker_audit import write_audit_event
from projects.alphahunter.broker.broker_redaction import redact

from .etrade_client import ETradeClient
from .etrade_config import credentials_from_env, load_etrade_config

OUT = Path("projects/alphahunter/output/broker/etrade")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="E*TRADE broker health")
    parser.add_argument("--read-only", action="store_true")
    parser.add_argument("--config")
    args = parser.parse_args(argv)
    payload = run_health(read_only=args.read_only, config_path=args.config)
    write_health_outputs(payload)
    print(f"E*TRADE broker health: {payload.get('status')} (enabled: {payload.get('enabled')})")
    return 0 if payload.get("status") != "failed" else 2


def run_health(*, read_only: bool = False, config_path: str | None = None, client: Any | None = None) -> dict[str, Any]:
    config = load_etrade_config(config_path)
    creds = credentials_from_env()
    payload: dict[str, Any] = {
        "generated_at": _utc_now(),
        "broker_name": "etrade",
        "enabled": bool(config.get("enabled")),
        "environment": config.get("environment", "sandbox"),
        "mode": config.get("mode", "disabled"),
        "read_only_requested": bool(read_only),
        "read_only_connected": False,
        "order_preview_enabled": bool(config.get("allow_sandbox_preview") or config.get("allow_production_preview")),
        "live_place_enabled": bool(config.get("allow_live_place")),
        "kill_switch_enabled": bool(config.get("kill_switch_enabled", True)),
        "credentials_present": bool(creds.get("consumer_key") and creds.get("consumer_secret")),
        "warnings": [],
        "errors": [],
        "status": "disabled",
    }
    if not payload["enabled"] or not config.get("allow_read_only"):
        payload["warnings"].append("E*TRADE broker integration is disabled by default.")
        return payload
    if read_only:
        active_client = client or ETradeClient(config)
        try:
            accounts = active_client.accounts()
            payload.update({"status": "read_only_connected", "read_only_connected": True, "accounts": redact(accounts)})
            write_audit_event("account_sync", environment=str(config.get("environment")), status="succeeded", details={"accounts": accounts})
        except Exception as exc:  # safe CLI report
            payload.update({"status": "failed"})
            payload["errors"].append(f"{type(exc).__name__}: {exc}")
            write_audit_event("account_sync", environment=str(config.get("environment")), status="failed", message=type(exc).__name__)
    return redact(payload)


def write_health_outputs(payload: dict[str, Any]) -> dict[str, str]:
    OUT.mkdir(parents=True, exist_ok=True)
    json_path = OUT / "latest_broker_health.json"
    html_path = OUT / "latest_broker_health.html"
    json_path.write_text(json.dumps(redact(payload), indent=2, sort_keys=True), encoding="utf-8")
    rows = "".join(f"<tr><th>{html.escape(str(k))}</th><td>{html.escape(str(v))}</td></tr>" for k, v in redact(payload).items() if k not in {"accounts"})
    html_path.write_text(
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>{html.escape(PREVIEW_DESK_NAME)} E*TRADE Broker Health</title>"
        f"<link rel='icon' href='{favicon_data_uri()}'>"
        "<style>body{font-family:Arial,sans-serif;color:#111827;margin:28px}.brand{display:flex;gap:10px;align-items:center}.brand img{width:48px;height:auto}table{border-collapse:collapse;width:100%}th,td{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left}</style>"
        "</head><body>"
        f"<div class='brand'>{data_uri_img_tag('icon_mark', width=48)}<h1>{html.escape(PREVIEW_DESK_NAME)} E*TRADE Broker Health</h1></div><table>{rows}</table></body></html>",
        encoding="utf-8",
    )
    return {"broker_health_json": str(json_path), "broker_health_html": str(html_path)}


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


if __name__ == "__main__":
    raise SystemExit(main())
