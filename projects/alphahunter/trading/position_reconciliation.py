"""Reconcile local sandbox ledger positions against broker positions and orders."""

from __future__ import annotations

from typing import Any

from .broker_account_state import extract_open_orders, extract_positions, load_account_snapshot
from .sandbox_paper_ledger import compute_positions


def _qty_map(rows: list[dict[str, Any]], *, quantity_key: str) -> dict[str, float]:
    mapped: dict[str, float] = {}
    for row in rows:
        ticker = str(row.get("ticker") or "").upper()
        if not ticker:
            continue
        mapped[ticker] = mapped.get(ticker, 0.0) + float(row.get(quantity_key) or 0)
    return mapped


def reconcile_positions(
    *,
    ledger_positions: list[dict[str, Any]] | None = None,
    broker_positions: list[dict[str, Any]] | None = None,
    broker_orders: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    ledger = ledger_positions if ledger_positions is not None else compute_positions()
    broker = broker_positions or []
    ledger_qty = _qty_map(ledger, quantity_key="net_quantity")
    broker_qty = _qty_map(broker, quantity_key="quantity")
    tickers = sorted(set(ledger_qty) | set(broker_qty))
    mismatches = []
    for ticker in tickers:
        left = float(ledger_qty.get(ticker) or 0)
        right = float(broker_qty.get(ticker) or 0)
        if abs(left - right) > 1e-9:
            mismatches.append({"ticker": ticker, "ledger_quantity": left, "broker_quantity": right})
    return {
        "matched": not mismatches,
        "mismatches": mismatches,
        "ledger_positions": ledger,
        "broker_positions": broker,
        "broker_orders": broker_orders or [],
        "status": "matched" if not mismatches else "mismatch",
    }


def reconcile_with_broker(client: Any, account_id_key: str, *, ledger_positions: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    snapshot = load_account_snapshot(client, account_id_key)
    result = reconcile_positions(
        ledger_positions=ledger_positions,
        broker_positions=snapshot.get("positions") or [],
        broker_orders=snapshot.get("open_orders") or [],
    )
    result["account_snapshot"] = snapshot
    if snapshot.get("errors"):
        result["matched"] = False
        result["status"] = "broker_snapshot_failed"
        result["errors"] = snapshot["errors"]
    if not result.get("matched"):
        from projects.alphahunter.broker.broker_alerts import ALERT_RECONCILIATION_FAILURE, emit_broker_alert
        from projects.alphahunter.broker.broker_audit import write_audit_event

        write_audit_event("position_reconciliation_failed", status="blocked", details={"status": result.get("status"), "mismatches": result.get("mismatches")})
        emit_broker_alert(
            ALERT_RECONCILIATION_FAILURE,
            message="Sandbox ledger and broker positions do not reconcile.",
            details={"status": result.get("status"), "mismatches": result.get("mismatches"), "errors": result.get("errors")},
        )
    return result


def positions_for_sell_source(
    source: str,
    *,
    client: Any | None = None,
    account_id_key: str | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    source_key = str(source or "local-ledger").strip().lower()
    ledger = compute_positions()
    if source_key in {"local-ledger", "local_ledger"}:
        return ledger, {"source": "local-ledger", "reconciled": False}
    if client is None or not account_id_key:
        raise ValueError(f"Sell source {source_key} requires a broker client and account.")
    snapshot = load_account_snapshot(client, account_id_key)
    if snapshot.get("errors"):
        raise ValueError("Broker snapshot failed during sell-source resolution: " + ", ".join(snapshot["errors"]))
    broker_positions = [
        {
            "ticker": item["ticker"],
            "net_quantity": int(float(item.get("quantity") or 0)),
            "average_buy_price": item.get("average_price"),
            "last_buy_price": item.get("average_price"),
            "eligible_to_sell": float(item.get("quantity") or 0) > 0,
        }
        for item in snapshot.get("positions") or []
        if float(item.get("quantity") or 0) > 0
    ]
    if source_key in {"broker-portfolio", "broker_portfolio"}:
        return broker_positions, {"source": "broker-portfolio", "account_snapshot": snapshot}
    if source_key in {"broker-orders", "broker_orders"}:
        filled: dict[str, dict[str, Any]] = {}
        for order in snapshot.get("open_orders") or []:
            ticker = str(order.get("ticker") or "").upper()
            qty = float(order.get("filled_quantity") or 0)
            if ticker and qty > 0:
                filled[ticker] = {
                    "ticker": ticker,
                    "net_quantity": int(qty),
                    "average_buy_price": None,
                    "last_buy_price": None,
                    "eligible_to_sell": True,
                }
        # Open orders are working; executed quantity is taken from broker portfolio when present.
        if not filled:
            return broker_positions, {"source": "broker-orders", "account_snapshot": snapshot, "fallback": "broker-portfolio"}
        return list(filled.values()), {"source": "broker-orders", "account_snapshot": snapshot}
    if source_key == "reconciled":
        report = reconcile_positions(ledger_positions=ledger, broker_positions=snapshot.get("positions") or [], broker_orders=snapshot.get("open_orders") or [])
        if not report["matched"]:
            raise ValueError("Ledger and broker positions do not reconcile.")
        return ledger, {"source": "reconciled", "reconciliation": report, "account_snapshot": snapshot}
    raise ValueError(f"Unsupported sell source: {source}")
