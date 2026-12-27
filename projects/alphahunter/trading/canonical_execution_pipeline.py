"""Canonical candidate-to-ticket pipeline shared by sandbox, preview, and live."""

from __future__ import annotations

from typing import Any, Callable

from projects.alphahunter.broker.broker_errors import BrokerOrderError
from projects.alphahunter.trading.execution_fill.execution_fill_engine import run_execution_fill
from projects.alphahunter.trading.execution_fill.execution_fill_types import ExecutionFillRequest

from .event_risk import event_risk_blockers
from .risk_position_sizing import sizing_from_config
from .stale_report_gate import assert_report_actionable, is_stale_report
from .trade_config import load_trade_config
from .trade_eligibility import candidate_from_top_pick, evaluate_trade_candidate
from .trade_risk_limits import check_trade_risk_limits
from .trade_ticket_builder import build_trade_ticket

QuoteValidator = Callable[[list[dict[str, Any]], dict[str, Any]], None]
NewsValidator = Callable[[list[dict[str, Any]], dict[str, Any]], None]
TicketBuilder = Callable[[dict[str, Any], str, str, int, str], Any]


CANONICAL_STAGES = (
    "candidate",
    "execution_fill",
    "quote_refresh",
    "news_sentiment",
    "risk_account_check",
)


def run_canonical_execution_pipeline(
    *,
    request: ExecutionFillRequest,
    candidates: list[dict[str, Any]],
    environment: str,
    automation_config: dict[str, Any] | None = None,
    quote_validator: QuoteValidator | None = None,
    news_validator: NewsValidator | None = None,
    ticket_builder: TicketBuilder | None = None,
    digest_payload: dict[str, Any] | None = None,
    account_snapshot: dict[str, Any] | None = None,
    trade_config: dict[str, Any] | None = None,
    confirmation_required: bool = False,
    quantity_override: int | None = None,
    write_outputs: bool = False,
) -> dict[str, Any]:
    """Run the shared pre-trade path. Environment only changes sizing and confirmation."""

    config = trade_config or load_trade_config()
    payload: dict[str, Any] = {
        "environment": environment,
        "stages": list(CANONICAL_STAGES),
        "confirmation_required": confirmation_required,
        "tickets": [],
        "rejections": [],
        "errors": [],
        "status": "blocked",
    }
    if digest_payload is not None:
        assert_report_actionable(digest_payload)
    stale_rows = [
        item
        for item in candidates
        if is_stale_report(item.get("row") if isinstance(item.get("row"), dict) else item)
    ]
    if stale_rows:
        raise BrokerOrderError("Stale fallback report is non-actionable; order ticket generation is blocked.")

    snapshot = account_snapshot or {"positions": [], "open_orders": [], "buying_power": None, "account_value": None}
    if request.exclude_open_orders:
        request.open_order_tickers = [
            str(item.get("ticker") or item.get("symbol") or "").upper()
            for item in snapshot.get("open_orders") or []
            if str(item.get("ticker") or item.get("symbol") or "").strip()
        ]
        request.open_orders_loaded = True
    fill_result = run_execution_fill(
        request,
        candidates,
        automation_config=automation_config,
        quote_validator=quote_validator,
        news_validator=news_validator,
        ticket_builder=ticket_builder,
        write_outputs=write_outputs,
    )
    payload["execution_fill"] = fill_result.to_dict()
    existing = [str(item.get("ticker") or "").upper() for item in snapshot.get("positions") or []]
    open_orders = [str(item.get("ticker") or item.get("symbol") or "").upper() for item in snapshot.get("open_orders") or []]
    built: list[dict[str, Any]] = []
    for ticket in fill_result.tickets_for_broker:
        row = ticket.to_dict() if hasattr(ticket, "to_dict") else dict(ticket)
        eligibility = evaluate_trade_candidate(
            row,
            config,
            existing_positions=existing,
            open_orders=open_orders,
            buying_power=snapshot.get("buying_power"),
            current_positions=snapshot.get("positions") or [],
            account_equity=snapshot.get("account_value"),
        )
        if not eligibility.eligible:
            payload["rejections"].append({"ticker": row.get("ticker"), "failed": eligibility.failed, "stage": "risk_account_check"})
            continue
        event_failed = event_risk_blockers(row, block_days=int((config.get("trade_quality_gate") or {}).get("block_event_risk_within_days", 3) or 0))
        if event_failed:
            payload["rejections"].append({"ticker": row.get("ticker"), "failed": event_failed, "stage": "risk_account_check"})
            continue
        candidate = candidate_from_top_pick(row)
        if environment == "production_preview_only":
            sized_qty = 1
            limit_price = float(row.get("limit_price") or row.get("current_price") or 0)
            trade_ticket = build_trade_ticket(candidate, config, quantity_override=sized_qty, account_equity=snapshot.get("account_value"), buying_power=snapshot.get("buying_power"))
        else:
            trade_ticket = build_trade_ticket(
                candidate,
                config,
                account_equity=snapshot.get("account_value") or snapshot.get("buying_power"),
                buying_power=snapshot.get("buying_power"),
                quantity_override=quantity_override,
            )
            limit_price = trade_ticket.limit_price
        risk = check_trade_risk_limits(
            trade_ticket,
            config,
            open_position_count=len([item for item in snapshot.get("positions") or [] if float(item.get("quantity") or 0)]),
            symbol_position_notional=sum(
                float(item.get("market_value") or 0)
                for item in snapshot.get("positions") or []
                if str(item.get("ticker") or "").upper() == trade_ticket.ticker
            ),
        )
        if not risk.passed:
            payload["rejections"].append({"ticker": trade_ticket.ticker, "failed": risk.failed, "stage": "risk_account_check"})
            continue
        built.append(
            {
                "environment_ticket": row,
                "trade_ticket": trade_ticket.to_dict(),
                "sizing": sizing_from_config(
                    {**row, "limit_price": limit_price},
                    config,
                    account_equity=snapshot.get("account_value") or snapshot.get("buying_power"),
                    buying_power=snapshot.get("buying_power"),
                    quantity_override=1 if environment == "production_preview_only" else quantity_override,
                ),
            }
        )
    payload["tickets"] = built
    payload["status"] = "ready" if built else "no_eligible_tickets"
    payload["shared_pipeline"] = True
    return payload


def environment_sizing_mode(environment: str) -> str:
    if environment == "production_preview_only":
        return "preview_one_share"
    return "risk_per_trade"
