"""Live trading status, dry-run, and guarded placement CLI."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import TRADE_GUARD_NAME
from projects.alphahunter.broker.broker_audit import write_audit_event
from projects.alphahunter.broker.broker_errors import BrokerSafetyError
from projects.alphahunter.broker.etrade.etrade_account_selection import resolve_account_id_key
from projects.alphahunter.broker.etrade.etrade_config import load_etrade_config
from projects.alphahunter.broker.etrade.etrade_orders import place_order, preview_order, ticket_preview_fingerprint
from projects.alphahunter.broker.etrade.etrade_types import ETradeOrderTicket

from .trade_config import load_trade_config
from .trade_eligibility import candidate_from_top_pick, evaluate_trade_candidate
from .trade_risk_limits import check_trade_risk_limits
from .trade_ticket_builder import build_trade_ticket

TOP_PICKS_PATH = Path("projects/alphahunter/output/nightly/core_watchlist/latest_sp500_top_picks.json")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=f"{TRADE_GUARD_NAME} live trade guard")
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--place-live", action="store_true")
    parser.add_argument("--from-latest-top-picks", action="store_true")
    parser.add_argument("--manual-confirmation", default="")
    parser.add_argument("--config")
    args = parser.parse_args(argv)

    if args.status or not (args.dry_run or args.place_live):
        status = guard_status(args.config)
        print(_format_status(status))
        return 0
    result = run_live_guard(
        config_path=args.config,
        dry_run=args.dry_run,
        place_live=args.place_live,
        from_latest_top_picks=args.from_latest_top_picks,
        manual_confirmation=args.manual_confirmation,
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("status") not in {"failed"} else 2


def guard_status(config_path: str | None = None) -> dict[str, Any]:
    cfg = load_etrade_config(config_path)
    return {
        "broker_enabled": bool(cfg.get("enabled")),
        "environment": cfg.get("environment", "sandbox"),
        "live_placement": "enabled" if cfg.get("allow_live_place") else "disabled",
        "production_preview": "enabled" if cfg.get("allow_production_preview") else "disabled",
        "sandbox_place": "enabled" if cfg.get("allow_sandbox_place") else "disabled",
        "kill_switch": "enabled" if cfg.get("kill_switch_enabled", True) else "disabled",
        "same_day_exits": "allowed" if cfg.get("same_day_exit", {}).get("allowed") else "blocked",
        "market_orders": "allowed" if cfg.get("allow_market_orders") else "blocked",
        "options": "allowed" if cfg.get("allow_options") else "blocked",
        "short_selling": "allowed" if cfg.get("allow_short_selling") else "blocked",
        "manual_confirmation_required": bool(cfg.get("require_manual_confirmation", True)),
    }


def run_live_guard(
    *,
    config_path: str | None = None,
    dry_run: bool = False,
    place_live: bool = False,
    from_latest_top_picks: bool = False,
    manual_confirmation: str = "",
    client: Any | None = None,
) -> dict[str, Any]:
    config = load_trade_config(config_path)
    broker_config = load_etrade_config(config_path)
    payload: dict[str, Any] = {
        "status": "blocked",
        "dry_run": dry_run,
        "place_live": place_live,
        "evaluated": [],
        "tickets": [],
        "errors": [],
        "warnings": [],
    }
    picks = _load_top_picks() if from_latest_top_picks else []
    for pick in picks:
        result = evaluate_trade_candidate(pick, config)
        payload["evaluated"].append(result.to_dict())
        if not result.eligible:
            write_audit_event("trade_gate_failed", status="blocked", details=result.to_dict())
            continue
        candidate = candidate_from_top_pick(pick)
        ticket = build_trade_ticket(candidate, config)
        risk = check_trade_risk_limits(ticket, config)
        if not risk.passed:
            payload["evaluated"][-1]["risk_limit_failed"] = risk.failed
            continue
        payload["tickets"].append(ticket.to_dict())
        write_audit_event("trade_gate_passed", status="passed", details={"ticker": candidate.ticker, "ticket": ticket.to_dict()})
        if dry_run:
            payload["status"] = "dry_run_passed"
            continue
        if place_live:
            _place_live(ticket, broker_config, manual_confirmation=manual_confirmation, client=client)
            payload["status"] = "placed"
            break
    if not payload["tickets"] and not payload["errors"]:
        payload["status"] = "no_eligible_tickets"
    return payload


def _place_live(ticket, broker_config: dict[str, Any], *, manual_confirmation: str, client: Any | None = None) -> None:
    if not broker_config.get("enabled") or not broker_config.get("allow_live_place") or broker_config.get("environment") != "production":
        raise BrokerSafetyError("Live placement requires enabled production config with allow_live_place=true.")
    if broker_config.get("kill_switch_enabled", True):
        raise BrokerSafetyError("Kill switch is enabled.")
    expected = f"CONFIRM LIVE LIMIT BUY {ticket.ticker} {ticket.quantity} @ {ticket.limit_price:.2f}"
    if broker_config.get("require_manual_confirmation", True) and manual_confirmation != expected:
        raise BrokerSafetyError("Manual confirmation phrase did not match.")
    account_id_key = resolve_account_id_key(environment="production", required=True)
    from projects.alphahunter.broker.etrade.etrade_client import ETradeClient

    active_client = client or ETradeClient(broker_config)
    etrade_ticket = ETradeOrderTicket(symbol=ticket.ticker, quantity=ticket.quantity, limit_price=ticket.limit_price)
    preview = preview_order(active_client, account_id_key, etrade_ticket, {**broker_config, "allow_production_preview": True})
    if not preview.preview_id:
        raise BrokerSafetyError("Preview did not return previewId.")
    place_order(active_client, account_id_key, etrade_ticket, preview_id=preview.preview_id, preview_fingerprint=ticket_preview_fingerprint(etrade_ticket), config=broker_config)
    write_audit_event("live_order_place_succeeded", environment="production", status="succeeded", details={"ticker": ticket.ticker, "quantity": ticket.quantity})


def _load_top_picks(path: Path = TOP_PICKS_PATH) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    payload = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(payload, dict):
        rows = payload.get("top5") or payload.get("top_picks") or payload.get("picks") or payload.get("items") or []
        return [row for row in rows if isinstance(row, dict)]
    return [row for row in payload if isinstance(row, dict)] if isinstance(payload, list) else []


def _format_status(status: dict[str, Any]) -> str:
    return "\n".join(
        [
            f"broker enabled: {str(status['broker_enabled']).lower()}",
            f"live placement: {status['live_placement']}",
            f"kill switch: {status['kill_switch']}",
            f"same-day exits: {status['same_day_exits']}",
            f"market orders: {status['market_orders']}",
            f"options: {status['options']}",
        ]
    )


if __name__ == "__main__":
    raise SystemExit(main())
