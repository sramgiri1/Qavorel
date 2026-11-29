"""Production preview-only pipeline for eligible Top Picks."""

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
from projects.alphahunter.broker.broker_errors import BrokerSafetyError
from projects.alphahunter.broker.broker_redaction import redact
from projects.alphahunter.broker.etrade.etrade_account_selection import resolve_account_id_key
from projects.alphahunter.broker.etrade.etrade_client import ETradeClient
from projects.alphahunter.broker.etrade.etrade_config import load_etrade_config
from projects.alphahunter.broker.etrade.etrade_preview import preview_equity_limit_order
from projects.alphahunter.broker.etrade.etrade_types import ETradeOrderTicket

from .live_trade_guard import _load_top_picks
from .trade_config import load_trade_config
from .trade_eligibility import candidate_from_top_pick, evaluate_trade_candidate
from .trade_ticket_builder import build_trade_ticket

OUT = Path("projects/alphahunter/output/broker/etrade/previews")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=f"{PREVIEW_DESK_NAME} production preview pipeline")
    parser.add_argument("--production-preview-only", action="store_true")
    parser.add_argument("--from-latest-top-picks", action="store_true")
    parser.add_argument("--max-previews", type=int, default=1)
    parser.add_argument("--config")
    args = parser.parse_args(argv)
    payload = run_preview_pipeline(
        config_path=args.config,
        production_preview_only=args.production_preview_only,
        from_latest_top_picks=args.from_latest_top_picks,
        max_previews=args.max_previews,
    )
    write_preview_outputs(payload)
    print(f"Production preview pipeline: {payload.get('status')}")
    return 0 if payload.get("status") not in {"failed"} else 2


def run_preview_pipeline(
    *,
    config_path: str | None = None,
    production_preview_only: bool = False,
    from_latest_top_picks: bool = False,
    max_previews: int = 1,
    client: Any | None = None,
) -> dict[str, Any]:
    broker_config = load_etrade_config(config_path)
    trade_config = load_trade_config(config_path)
    payload: dict[str, Any] = {"generated_at": _utc_now(), "status": "blocked", "previews": [], "errors": [], "warnings": []}
    try:
        if not production_preview_only:
            raise BrokerSafetyError("Use --production-preview-only to run real-account previews.")
        if not broker_config.get("enabled"):
            raise BrokerSafetyError("E*TRADE broker integration is disabled.")
        if broker_config.get("environment") != "production" or not broker_config.get("allow_production_preview"):
            raise BrokerSafetyError("Production preview-only is disabled by config.")
        if broker_config.get("allow_live_place"):
            raise BrokerSafetyError("Preview-only refuses configs with live placement enabled.")
        account_id_key = resolve_account_id_key(environment="production", required=True)
        active_client = client or ETradeClient(broker_config)
        for pick in (_load_top_picks() if from_latest_top_picks else [])[: max(0, int(max_previews))]:
            eligibility = evaluate_trade_candidate(pick, trade_config)
            if not eligibility.eligible:
                payload["warnings"].append({"ticker": pick.get("ticker"), "blocked": eligibility.failed})
                continue
            candidate = candidate_from_top_pick(pick)
            ticket = build_trade_ticket(candidate, trade_config)
            etrade_ticket = ETradeOrderTicket(symbol=ticket.ticker, quantity=ticket.quantity, limit_price=ticket.limit_price)
            preview = preview_equity_limit_order(active_client, account_id_key, etrade_ticket, broker_config)
            payload["previews"].append(redact({"ticker": ticket.ticker, "ticket": ticket.to_dict(), "preview": preview}))
            write_audit_event("order_preview_succeeded", environment="production", status="succeeded", details={"ticker": ticket.ticker})
        payload["status"] = "succeeded" if payload["previews"] else "no_eligible_previews"
    except Exception as exc:
        payload["status"] = "failed" if broker_config.get("allow_production_preview") else "blocked"
        payload["errors"].append(f"{type(exc).__name__}: {exc}")
        write_audit_event("order_preview_requested", environment="production", status=payload["status"], message=type(exc).__name__)
    return redact(payload)


def write_preview_outputs(payload: dict[str, Any]) -> dict[str, str]:
    OUT.mkdir(parents=True, exist_ok=True)
    json_path = OUT / "latest_production_previews.json"
    html_path = OUT / "latest_production_previews.html"
    json_path.write_text(json.dumps(redact(payload), indent=2, sort_keys=True), encoding="utf-8")
    rows = "".join(f"<tr><th>{html.escape(str(k))}</th><td>{html.escape(str(v))}</td></tr>" for k, v in redact(payload).items())
    html_path.write_text(
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>{html.escape(PREVIEW_DESK_NAME)} Production Preview Only</title>"
        f"<link rel='icon' href='{favicon_data_uri()}'>"
        "<style>body{font-family:Arial,sans-serif;color:#111827;margin:28px}.brand{display:flex;gap:10px;align-items:center}.brand img{width:48px;height:auto}table{border-collapse:collapse;width:100%}th,td{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left}</style>"
        "</head><body>"
        f"<div class='brand'>{data_uri_img_tag('icon_mark', width=48)}<h1>{html.escape(PREVIEW_DESK_NAME)} Production Preview Only</h1></div><table>{rows}</table></body></html>",
        encoding="utf-8",
    )
    return {"production_previews_json": str(json_path), "production_previews_html": str(html_path)}


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


if __name__ == "__main__":
    raise SystemExit(main())
