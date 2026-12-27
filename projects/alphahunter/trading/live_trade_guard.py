"""Live trading status, dry-run, and guarded placement CLI."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import TRADE_GUARD_NAME
from projects.alphahunter.broker.broker_audit import write_audit_event
from projects.alphahunter.broker.broker_errors import BrokerSafetyError
from projects.alphahunter.broker.etrade.etrade_account_selection import resolve_account_id_key
from projects.alphahunter.broker.etrade.etrade_config import load_etrade_config
from projects.alphahunter.broker.etrade.etrade_orders import extract_order_id, place_order, preview_order, ticket_preview_fingerprint
from projects.alphahunter.broker.etrade.etrade_types import ETradeOrderTicket
from projects.alphahunter.nightly.news_catalysts.news_config import NewsCatalystConfig
from projects.alphahunter.nightly.news_catalysts.news_integration import run_news_catalyst_gate_for_candidates
from projects.alphahunter.trading.execution_fill.execution_candidate_loader import order_candidates
from projects.alphahunter.trading.execution_fill.execution_fill_engine import run_execution_fill
from projects.alphahunter.trading.execution_fill.execution_fill_types import ExecutionFillRequest, ExecutionMode
from projects.alphahunter.trading.production_preview_pipeline import (
    DEFAULT_DIGEST_JSON,
    _load_candidate_rows,
    _production_execution_ticket_builder,
)
from projects.alphahunter.trading.production_preview_ticket_builder import ProductionPreviewTicket

from .broker_account_state import load_account_snapshot, open_order_tickers, position_tickers
from .order_fill_poller import poll_order_fill
from .position_reconciliation import reconcile_with_broker
from .protective_exits import monitor_protective_exits
from .quote_freshness import order_quote_blockers
from .risk_halt import evaluate_risk_halt, mark_to_market_equity, runtime_kill_switch_tripped
from .trade_config import load_trade_config
from .trade_eligibility import candidate_from_top_pick, evaluate_trade_candidate
from .trade_risk_limits import check_trade_risk_limits
from .canonical_execution_pipeline import CANONICAL_STAGES
from .trade_ticket_builder import build_trade_ticket

TOP_PICKS_PATH = Path("projects/alphahunter/output/nightly/core_watchlist/latest_sp500_top_picks.json")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=f"{TRADE_GUARD_NAME} live trade guard")
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--place-live", action="store_true")
    parser.add_argument("--from-latest-top-picks", action="store_true")
    parser.add_argument("--digest-json")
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
        digest_json_path=args.digest_json,
        manual_confirmation=args.manual_confirmation,
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("status") not in {"failed"} else 2


def guard_status(config_path: str | None = None) -> dict[str, Any]:
    cfg = load_etrade_config(config_path)
    live_unlocked = _live_place_reachable(cfg)
    return {
        "broker_enabled": bool(cfg.get("enabled")),
        "environment": cfg.get("environment", "sandbox"),
        "live_placement": "enabled" if cfg.get("allow_live_place") else "disabled",
        "production_preview": "enabled" if cfg.get("allow_production_preview") else "disabled",
        "sandbox_place": "enabled" if cfg.get("allow_sandbox_place") else "disabled",
        "kill_switch": "enabled" if cfg.get("kill_switch_enabled", True) or runtime_kill_switch_tripped() else "disabled",
        "same_day_exits": "allowed" if cfg.get("same_day_exit", {}).get("allowed") else "blocked",
        "market_orders": "allowed" if cfg.get("allow_market_orders") else "blocked",
        "options": "allowed" if cfg.get("allow_options") else "blocked",
        "short_selling": "allowed" if cfg.get("allow_short_selling") else "blocked",
        "manual_confirmation_required": bool(cfg.get("require_manual_confirmation", True)),
        "live_place_reachable": live_unlocked,
        "live_trading_locked": not live_unlocked,
    }


def run_live_guard(
    *,
    config_path: str | None = None,
    dry_run: bool = False,
    place_live: bool = False,
    from_latest_top_picks: bool = False,
    digest_json_path: str | Path | None = None,
    manual_confirmation: str = "",
    client: Any | None = None,
    candidates: list[dict[str, Any]] | None = None,
    quote_validator: Any | None = None,
    news_validator: Any | None = None,
    account_snapshot: dict[str, Any] | None = None,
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
        "execution_fill": None,
        "canonical_stages": list(CANONICAL_STAGES),
        "account_snapshot": None,
        "reconciliation": None,
        "risk_halt": None,
    }
    if place_live and (runtime_kill_switch_tripped() or broker_config.get("kill_switch_enabled", True)):
        payload["errors"].append("Kill switch is enabled.")
        payload["status"] = "blocked"
        return payload
    try:
        from .stale_report_gate import assert_report_actionable, is_stale_report

        if digest_json_path:
            assert_report_actionable(None, path=digest_json_path)
        candidate_rows = candidates if candidates is not None else _load_live_candidates(
            from_latest_top_picks=from_latest_top_picks,
            digest_json_path=digest_json_path,
        )
        if any(is_stale_report(item.get("row") if isinstance(item.get("row"), dict) else item) for item in candidate_rows):
            raise BrokerSafetyError("Stale fallback report is non-actionable; live ticket generation is blocked.")
        fill_request = ExecutionFillRequest(
            run_id=f"live-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}",
            profile_name="live-trade-guard",
            execution_mode=ExecutionMode.PRODUCTION_PREVIEW,
            target_ticket_count=1,
            quantity=1,
            broker_environment="production",
            preview_only=not place_live,
            place_allowed=False,
            production_place_allowed=False,
            live_place_allowed=False,
            exclude_existing_holdings=True,
            require_fresh_quote=True,
            require_fresh_news=True,
            sentiment_risk_mode="conservative",
            sentiment_check_required=True,
        )
        if account_snapshot:
            fill_request.open_order_tickers = [
                str(item.get("ticker") or item.get("symbol") or "").upper()
                for item in account_snapshot.get("open_orders") or []
                if str(item.get("ticker") or item.get("symbol") or "").strip()
            ]
            fill_request.open_orders_loaded = True
        fill_result = run_execution_fill(
            fill_request,
            candidate_rows,
            broker_client=client,
            automation_config={
                "require_realtime_quotes": True,
                "block_sandbox_if_delayed_quote": True,
                "require_sandbox_quote_validation": True,
                "allow_yfinance_order_pricing": False,
                "etrade_market_data": {"enabled": True, "environment": "production"},
                "market_data_primary": "etrade",
            },
            quote_validator=quote_validator or _live_quote_validator,
            news_validator=news_validator or _live_news_validator,
            ticket_builder=_production_execution_ticket_builder(),
            write_outputs=False,
        )
        payload["execution_fill"] = fill_result.to_dict()
        if not fill_result.tickets_for_broker:
            payload["status"] = "no_eligible_tickets"
            payload["errors"].append(f"Execution fill produced no live ticket: {fill_result.terminal_status}")
            return payload
        preview_ticket = fill_result.tickets_for_broker[0]
        row = preview_ticket.to_dict() if hasattr(preview_ticket, "to_dict") else dict(preview_ticket)
        quote_blockers = order_quote_blockers(row, require_realtime=True)
        if quote_blockers:
            payload["status"] = "blocked"
            payload["errors"].extend(quote_blockers)
            return payload

        account_id_key = None
        snapshot = account_snapshot
        active_client = client
        if snapshot is None:
            if place_live or client is not None:
                account_id_key = resolve_account_id_key(environment="production", required=True)
                from projects.alphahunter.broker.etrade.etrade_client import ETradeClient

                active_client = client or ETradeClient({**broker_config, "enabled": True, "allow_read_only": True, "environment": "production"})
                snapshot = load_account_snapshot(active_client, str(account_id_key))
                recon = reconcile_with_broker(active_client, str(account_id_key), ledger_positions=[])
                payload["reconciliation"] = recon
                if snapshot.get("errors"):
                    payload["errors"].append("Broker account snapshot failed.")
                    payload["status"] = "blocked"
                    return payload
            else:
                snapshot = {"positions": [], "open_orders": [], "buying_power": None, "account_value": None, "errors": []}
        payload["account_snapshot"] = {
            "position_count": len(snapshot.get("positions") or []),
            "open_order_count": len(snapshot.get("open_orders") or []),
            "buying_power": snapshot.get("buying_power"),
        }
        equity = mark_to_market_equity(snapshot.get("positions") or [], cash=float(snapshot.get("buying_power") or 0))
        halt = evaluate_risk_halt(equity=equity or float(snapshot.get("account_value") or 0), config=broker_config)
        payload["risk_halt"] = halt
        if halt.get("halted"):
            payload["errors"].append("Daily-loss or drawdown halt tripped the kill switch.")
            payload["status"] = "blocked"
            return payload

        pick = _ticket_to_pick(row)
        eligibility = evaluate_trade_candidate(
            pick,
            config,
            existing_positions=position_tickers(snapshot.get("positions") or []),
            open_orders=open_order_tickers(snapshot.get("open_orders") or []),
            buying_power=snapshot.get("buying_power"),
            current_positions=snapshot.get("positions") or [],
            account_equity=snapshot.get("account_value"),
        )
        payload["evaluated"].append(eligibility.to_dict())
        if not eligibility.eligible:
            write_audit_event("trade_gate_failed", status="blocked", details=eligibility.to_dict())
            payload["status"] = "blocked"
            return payload
        candidate = candidate_from_top_pick(pick)
        ticket = build_trade_ticket(
            candidate,
            config,
            account_equity=snapshot.get("account_value") or snapshot.get("buying_power"),
            buying_power=snapshot.get("buying_power"),
        )
        counters = _risk_counters(snapshot, ticket, pick)
        risk = check_trade_risk_limits(ticket, config, **counters)
        if not risk.passed:
            payload["evaluated"][-1]["risk_limit_failed"] = risk.failed
            payload["status"] = "blocked"
            return payload
        payload["tickets"].append(ticket.to_dict())
        write_audit_event("trade_gate_passed", status="passed", details={"ticker": candidate.ticker, "ticket": ticket.to_dict()})
        if dry_run or not place_live:
            payload["status"] = "dry_run_passed"
            return payload
        fill = _place_live(
            ticket,
            broker_config,
            manual_confirmation=manual_confirmation,
            client=active_client,
            preview_ticket=preview_ticket,
        )
        payload["status"] = "placed"
        payload["fill"] = fill
        payload["protective_exits"] = monitor_protective_exits(
            [{"ticker": ticket.ticker, "net_quantity": fill.get("filled_quantity") or ticket.quantity, "invalidation": pick.get("invalidation_level") or pick.get("invalidation"), "target_1": pick.get("target_1")}],
            {ticket.ticker: {"last_price": ticket.limit_price}},
            client=active_client,
            account_id_key=str(account_id_key or ""),
            config={**broker_config, "allow_production_preview": True, "allow_live_place": True, "environment": "production"},
            confirm=False,
        )
        return payload
    except Exception as exc:
        payload["status"] = "failed"
        payload["errors"].append(f"{type(exc).__name__}: {exc}")
        return payload


def _place_live(ticket, broker_config: dict[str, Any], *, manual_confirmation: str, client: Any | None = None, preview_ticket: Any | None = None) -> dict[str, Any]:
    if not broker_config.get("enabled") or not broker_config.get("allow_live_place") or broker_config.get("environment") != "production":
        raise BrokerSafetyError("Live placement requires enabled production config with allow_live_place=true.")
    if broker_config.get("kill_switch_enabled", True) or runtime_kill_switch_tripped():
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
    placed = place_order(active_client, account_id_key, etrade_ticket, preview_id=preview.preview_id, preview_fingerprint=ticket_preview_fingerprint(etrade_ticket), config=broker_config)
    order_id = extract_order_id(placed)
    fill = poll_order_fill(active_client, account_id_key, str(order_id or ""), requested_quantity=ticket.quantity, sleep_seconds=0)
    write_audit_event(
        "live_order_place_succeeded",
        environment="production",
        status="succeeded",
        details={"ticker": ticket.ticker, "quantity": ticket.quantity, "order_id": order_id, "fill_status": fill.get("fill_status"), "filled_quantity": fill.get("filled_quantity")},
    )
    return fill


def _load_live_candidates(*, from_latest_top_picks: bool, digest_json_path: str | Path | None) -> list[dict[str, Any]]:
    if digest_json_path or DEFAULT_DIGEST_JSON.exists():
        try:
            return _load_candidate_rows(digest_json_path=digest_json_path, source="fresh-run-ready-now")
        except Exception:
            if not from_latest_top_picks:
                raise
    picks = _load_top_picks()
    rows = []
    for index, pick in enumerate(picks, start=1):
        rows.append(
            {
                "source_section": "S&P 500 Ready Setup",
                "source_pool": "latest_top_picks",
                "source_type": "latest_top_picks",
                "source_rank": index,
                "row": dict(pick),
            }
        )
    return order_candidates(rows, selection_mode="live-first")


def _load_top_picks(path: Path = TOP_PICKS_PATH) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    payload = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(payload, dict):
        rows = payload.get("top5") or payload.get("top_picks") or payload.get("picks") or payload.get("items") or []
        return [row for row in rows if isinstance(row, dict)]
    return [row for row in payload if isinstance(row, dict)] if isinstance(payload, list) else []


def _live_quote_validator(candidates: list[dict[str, Any]], config: dict[str, Any]) -> None:
    from projects.alphahunter.trading.sandbox_paper_pipeline import _apply_quote_validation

    quote_config = dict(config)
    quote_config["require_sandbox_quote_validation"] = True
    quote_config["require_realtime_quotes"] = True
    quote_config["block_sandbox_if_delayed_quote"] = True
    quote_config["allow_yfinance_order_pricing"] = False
    _apply_quote_validation(candidates, quote_config)


def _live_news_validator(candidates: list[dict[str, Any]], config: dict[str, Any]) -> None:
    rows = [item.get("row") for item in candidates if isinstance(item.get("row"), dict)]
    missing = [row for row in rows if str(row.get("news_gate_status") or "").lower() in {"", "stale", "unavailable"}]
    if not missing:
        return
    news_config = NewsCatalystConfig(enabled=True, provider=str(config.get("_news_provider") or "auto"), provider_mode="live", max_news_calls=25, require_news_for_sandbox=True)
    run_news_catalyst_gate_for_candidates(missing, config=news_config, provider_config=config)


def _ticket_to_pick(row: dict[str, Any]) -> dict[str, Any]:
    pick = dict(row)
    pick.setdefault("source_universe", "sp500_top_picks")
    pick.setdefault("complete_research_setup", True)
    pick.setdefault("plan_geometry_status", "valid")
    pick.setdefault("setup_quality_score", row.get("setup_quality_score") or row.get("research_plan_quality_score") or 90)
    pick.setdefault("atr_check_label", row.get("atr_check_label") or row.get("atr_check") or "Realistic")
    pick.setdefault("volume_confirmation_label", row.get("volume_confirmation_label") or row.get("volume_confirmation") or "Positive")
    pick.setdefault("relative_strength_label", row.get("relative_strength_label") or row.get("relative_strength") or "Outperforming")
    pick.setdefault("rr_from_current_price_to_target_2", row.get("reward_risk") or row.get("rr_from_current_price_to_target_2") or 2.0)
    pick.setdefault("ideal_entry_low", row.get("entry_low") or row.get("ideal_entry_low"))
    pick.setdefault("ideal_entry_high", row.get("entry_high") or row.get("ideal_entry_high"))
    pick.setdefault("invalidation_level", row.get("invalidation") or row.get("invalidation_level"))
    pick.setdefault("current_price", row.get("current_price") or row.get("limit_price"))
    return pick


def _risk_counters(snapshot: dict[str, Any], ticket: Any, pick: dict[str, Any]) -> dict[str, Any]:
    positions = snapshot.get("positions") or []
    ticker = str(ticket.ticker).upper()
    symbol_notional = 0.0
    sector = str(pick.get("sector") or pick.get("sector_name") or "")
    sector_value = 0.0
    total_value = float(snapshot.get("account_value") or 0) or sum(float(item.get("market_value") or 0) for item in positions) or 1.0
    open_count = 0
    for item in positions:
        qty = float(item.get("quantity") or item.get("net_quantity") or 0)
        if qty:
            open_count += 1
        price = float(item.get("average_price") or item.get("average_buy_price") or 0)
        notional = float(item.get("market_value") or (qty * price) or 0)
        if str(item.get("ticker") or "").upper() == ticker:
            symbol_notional += notional
        if sector and str(item.get("sector") or "") == sector:
            sector_value += notional
    sector_increase = (sector_value + ticket.notional) / total_value if sector else 0.0
    return {
        "new_positions_today": open_count,
        "daily_notional_used": sum(float(item.get("market_value") or 0) for item in positions),
        "open_position_count": open_count,
        "symbol_position_notional": symbol_notional,
        "sector_exposure_increase": sector_increase,
    }


def _live_place_reachable(cfg: dict[str, Any]) -> bool:
    return bool(
        cfg.get("enabled")
        and cfg.get("allow_live_place")
        and str(cfg.get("environment") or "") == "production"
        and not cfg.get("kill_switch_enabled", True)
        and not runtime_kill_switch_tripped()
    )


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
