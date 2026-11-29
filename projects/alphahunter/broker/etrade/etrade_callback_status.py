"""Report localhost OAuth callback helper status without starting OAuth."""

from __future__ import annotations

import argparse
import html
import json
import socket
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.automation.smart_profiles.profile_resolver import load_dotenv_for_smart_profile
from projects.alphahunter.broker.broker_audit import write_audit_event
from projects.alphahunter.broker.broker_redaction import redact
from projects.alphahunter.branding.brand import PRODUCT_BRAND

from .etrade_config import load_etrade_config

OUT = Path("projects/alphahunter/output/broker/etrade/auth")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Qavorel E*TRADE OAuth callback status")
    parser.add_argument("--callback-port", type=int, default=8765)
    parser.add_argument("--config")
    args = parser.parse_args(argv)
    payload = run_callback_status(callback_port=int(args.callback_port or 8765), config_path=args.config)
    print(f"Callback status: {payload.get('status')}")
    print("Fallback mode: manual verifier")
    return 0


def run_callback_status(*, callback_port: int = 8765, config_path: str | None = None) -> dict[str, Any]:
    loaded_env = load_dotenv_for_smart_profile()
    cfg = load_etrade_config(config_path)
    callback_url = str((cfg.get("oauth") or {}).get("callback") or "oob")
    port_available = _port_available(callback_port)
    payload = {
        "generated_at": _now(),
        "profile": "callback-status",
        "env_files_loaded": loaded_env,
        "callback_helper_installed": True,
        "callback_url_configured_locally": callback_url not in {"", "oob"},
        "configured_callback_url": callback_url if callback_url != "oob" else "oob/manual",
        "callback_port": callback_port,
        "callback_port_available": port_available,
        "etrade_side_callback_registration": "unknown_unless_verified_by_real_callback_attempt",
        "fallback_mode": "manual_verifier",
        "status": "completed",
        "warnings": [] if callback_url != "oob" else ["OAuth callback is configured as oob/manual; manual verifier flow remains supported."],
        "errors": [],
    }
    paths = write_callback_status(payload)
    payload["output_paths"] = paths
    write_audit_event("callback_status_checked", environment=str(cfg.get("environment") or "sandbox"), status="completed", details={"callback_url_configured_locally": payload["callback_url_configured_locally"], "port_available": port_available})
    return payload


def write_callback_status(payload: dict[str, Any]) -> dict[str, str]:
    OUT.mkdir(parents=True, exist_ok=True)
    safe = redact(payload)
    json_path = OUT / "latest_callback_status.json"
    html_path = OUT / "latest_callback_status.html"
    json_path.write_text(json.dumps(safe, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    html_path.write_text(_render_html(safe), encoding="utf-8")
    return {"callback_status_json": str(json_path), "callback_status_html": str(html_path)}


def _port_available(port: int) -> bool:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind(("127.0.0.1", int(port)))
        return True
    except OSError:
        return False
    finally:
        sock.close()


def _render_html(payload: dict[str, Any]) -> str:
    rows = "".join(
        f"<tr><th>{html.escape(str(key))}</th><td><pre>{html.escape(json.dumps(value, indent=2, sort_keys=True) if isinstance(value, (dict, list)) else str(value))}</pre></td></tr>"
        for key, value in payload.items()
    )
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>{html.escape(PRODUCT_BRAND)} Callback Status</title>"
        "<style>body{font-family:Arial,sans-serif;color:#111827;margin:28px}table{border-collapse:collapse;width:100%}th,td{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left;vertical-align:top}pre{white-space:pre-wrap;margin:0}</style>"
        f"</head><body><h1>{html.escape(PRODUCT_BRAND)} E*TRADE Callback Status</h1><p>Manual verifier fallback remains supported.</p><table>{rows}</table></body></html>"
    )


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


if __name__ == "__main__":
    raise SystemExit(main())
