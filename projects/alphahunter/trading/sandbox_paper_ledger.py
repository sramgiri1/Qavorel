"""Local source-of-truth ledger for Qavorel sandbox paper orders."""

from __future__ import annotations

import fcntl
import html
import json
import os
import tempfile
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from projects.alphahunter.broker.broker_redaction import redact
from projects.alphahunter.branding.brand import PRODUCT_BRAND, brand_metadata

OUT = Path("projects/alphahunter/output/trading/sandbox_paper")
LEDGER_JSON = OUT / "sandbox_paper_ledger.json"
LEDGER_JSONL = OUT / "sandbox_paper_ledger.jsonl"
POSITIONS_JSON = OUT / "sandbox_paper_positions.json"
POSITIONS_HTML = OUT / "sandbox_paper_positions.html"
LATEST_ORDERS_JSON = OUT / "latest_sandbox_paper_orders.json"
LEDGER_LOCK = OUT / "sandbox_paper_ledger.lock"


def new_qavorel_order_id() -> str:
    return f"qavorel-sbx-{uuid.uuid4()}"


def _lock_path() -> Path:
    return Path(OUT) / "sandbox_paper_ledger.lock"


@contextmanager
def ledger_lock(*, exclusive: bool = True) -> Iterator[None]:
    """Serialize ledger readers and writers across dashboard and CLI processes."""
    Path(OUT).mkdir(parents=True, exist_ok=True)
    lock_path = _lock_path()
    with lock_path.open("a+", encoding="utf-8") as lock_file:
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH)
        try:
            yield
        finally:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def append_ledger_event(event: dict[str, Any]) -> dict[str, Any]:
    payload = {
        "qavorel_order_id": event.get("qavorel_order_id") or new_qavorel_order_id(),
        "created_at": event.get("created_at") or _now(),
        "environment": "sandbox",
        "production_endpoint_used": False,
        "live_order_placed": False,
        **event,
    }
    safe = redact(payload)
    with ledger_lock(exclusive=True):
        rows = _read_ledger_events_unlocked()
        rows.append(safe)
        _atomic_write_text(
            LEDGER_JSON,
            json.dumps({"events": rows, **brand_metadata(), "generated_at": _now()}, indent=2, sort_keys=True) + "\n",
        )
        with LEDGER_JSONL.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(safe, sort_keys=True) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        _write_positions_outputs_unlocked()
    return safe


def append_order_rows(order_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    written: list[dict[str, Any]] = []
    for row in order_rows:
        ticket = row.get("ticket") if isinstance(row.get("ticket"), dict) else {}
        if not ticket:
            continue
        action = str(ticket.get("order_action") or "BUY").upper()
        fill_status = _fill_status(row)
        quantity = ticket.get("quantity")
        limit_price = ticket.get("limit_price")
        event = {
            "qavorel_order_id": row.get("qavorel_order_id") or new_qavorel_order_id(),
            "client_order_id": row.get("client_order_id") or (row.get("preview_request") or {}).get("client_order_id"),
            "sandbox_order_id": row.get("order_id"),
            "broker_order_id": row.get("order_id"),
            "action": action,
            "ticker": ticket.get("ticker"),
            "quantity": quantity,
            "limit_price": limit_price,
            "preview_id": row.get("preview_id"),
            "preview_status": row.get("preview_status"),
            "place_status": row.get("place_status"),
            "cancel_status": row.get("cancel_status"),
            "source_section": ticket.get("source_section"),
            "setup_type": ticket.get("setup_type"),
            "readiness_at_entry": ticket.get("readiness_after_refresh") or ticket.get("readiness_badge"),
            "entry_timing_label": ticket.get("entry_timing_label"),
            "entry_price_quality": ticket.get("entry_price_quality"),
            "entry_low": ticket.get("entry_low"),
            "entry_high": ticket.get("entry_high"),
            "target_1": ticket.get("target_1"),
            "target_2": ticket.get("target_2"),
            "invalidation": ticket.get("invalidation"),
            "reward_risk": ticket.get("reward_risk"),
            "quote_provider": ticket.get("final_quote_provider") or ticket.get("quote_provider"),
            "quote_status": ticket.get("final_quote_status") or ticket.get("quote_realtime_status"),
            "quote_fetched_at": ticket.get("final_quote_fetched_at") or ticket.get("quote_fetched_at"),
            "plan_source": ticket.get("plan_source") or "saved",
            "plan_repair_status": ticket.get("plan_repair_status"),
            "quantity_mode": ticket.get("quantity_mode") or "fixed_shares",
            "requested_quantity": ticket.get("requested_quantity") or quantity,
            "quantity_source": ticket.get("quantity_source") or "user_cli_flag",
            "position_notional": ticket.get("position_notional") or _notional(quantity, limit_price),
            "fill_status": fill_status,
            "filled_quantity": row.get("filled_quantity") if row.get("filled_quantity") is not None else ticket.get("filled_quantity"),
            "average_fill_price": row.get("average_fill_price") if row.get("average_fill_price") is not None else ticket.get("average_fill_price"),
            "broker_status": row.get("broker_status"),
            "fill_assumption": ticket.get("fill_assumption") or "Sandbox paper P/L is simulated. Positions use broker fill status when available and never treat an unconfirmed place as filled.",
            "pnl_label": "simulated_sandbox_paper",
            "ticket_snapshot": ticket,
            "placed_at": _now() if row.get("place_status") == "succeeded" else None,
            "canceled_at": _now() if row.get("cancel_status") == "succeeded" else None,
            "broker_response_redacted": row.get("place_response"),
            "production_endpoint_used": False,
            "live_order_placed": False,
        }
        written.append(append_ledger_event(event))
    return written


def _fill_status(row: dict[str, Any]) -> str:
    if row.get("cancel_status") == "succeeded":
        return "canceled"
    explicit = str(row.get("fill_status") or "").lower()
    if explicit in {"filled", "partial", "working", "rejected", "canceled", "unknown"}:
        return explicit
    if row.get("place_status") == "failed" or row.get("preview_status") == "failed":
        return "rejected"
    if row.get("place_status") == "succeeded":
        filled = row.get("filled_quantity")
        try:
            if filled is not None and float(filled) > 0:
                requested = float((row.get("ticket") or {}).get("quantity") or filled)
                return "filled" if float(filled) >= requested else "partial"
        except (TypeError, ValueError):
            pass
        return "working"
    if row.get("preview_status") == "succeeded":
        return "previewed"
    if row.get("place_status") == "not_requested":
        return "previewed"
    return "unknown"


def _notional(quantity: Any, price: Any) -> float | None:
    try:
        return round(float(quantity) * float(price), 2)
    except (TypeError, ValueError):
        return None


def read_ledger_events(path: str | Path | None = None) -> list[dict[str, Any]]:
    with ledger_lock(exclusive=False):
        return _read_ledger_events_unlocked(path)


def _read_ledger_events_unlocked(path: str | Path | None = None) -> list[dict[str, Any]]:
    ledger_path = Path(path) if path else LEDGER_JSON
    if ledger_path.exists():
        try:
            payload = json.loads(ledger_path.read_text(encoding="utf-8"))
            rows = payload.get("events") if isinstance(payload, dict) else payload
            return [item for item in rows if isinstance(item, dict)] if isinstance(rows, list) else []
        except Exception:
            return []
    if LEDGER_JSONL.exists():
        rows: list[dict[str, Any]] = []
        for line in LEDGER_JSONL.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(item, dict):
                rows.append(item)
        return rows
    return _bootstrap_events_from_latest_orders()


def compute_positions(events: list[dict[str, Any]] | None = None, *, assume_filled: bool = False) -> list[dict[str, Any]]:
    rows = events if events is not None else read_ledger_events()
    positions: dict[str, dict[str, Any]] = {}
    for event in rows:
        if event.get("environment") != "sandbox":
            continue
        if event.get("place_status") != "succeeded":
            continue
        if event.get("cancel_status") == "succeeded":
            continue
        fill_status = str(event.get("fill_status") or "").lower()
        filled_quantity = event.get("filled_quantity")
        if fill_status in {"filled", "partial"}:
            quantity_source = filled_quantity if filled_quantity not in {None, ""} else event.get("quantity")
        elif assume_filled and fill_status in {"", "assumed_filled"}:
            quantity_source = event.get("quantity")
        else:
            continue
        ticker = str(event.get("ticker") or "").upper()
        if not ticker:
            continue
        quantity = int(float(quantity_source or 0))
        price = float(event.get("average_fill_price") or event.get("limit_price") or 0)
        if quantity <= 0 or price <= 0:
            continue
        pos = positions.setdefault(
            ticker,
            {
                "ticker": ticker,
                "quantity_bought": 0,
                "quantity_sold": 0,
                "net_quantity": 0,
                "average_buy_price": 0.0,
                "last_buy_price": None,
                "last_sell_price": None,
                "realized_paper_pnl": 0.0,
                "unrealized_paper_pnl_if_quote_available": None,
                "open_order_count": 0,
                "latest_order_ids": [],
                "latest_qavorel_order_ids": [],
                "latest_status": "",
                "eligible_to_sell": False,
                "notes": [],
                "source_section": event.get("source_section"),
                "setup_type": event.get("setup_type"),
                "readiness_at_entry": event.get("readiness_at_entry"),
                "entry_timing_label": event.get("entry_timing_label"),
                "entry_price_quality": event.get("entry_price_quality"),
                "quote_provider": event.get("quote_provider"),
                "quote_status": event.get("quote_status"),
                "plan_source": event.get("plan_source"),
                "quantity_mode": event.get("quantity_mode") or "fixed_shares",
                "fill_status": event.get("fill_status") or "working",
                "fill_assumption": event.get("fill_assumption"),
                "pnl_label": "simulated_sandbox_paper",
                "simulated": True,
                "target_1": event.get("target_1"),
                "target_2": event.get("target_2"),
                "invalidation": event.get("invalidation"),
                "reward_risk": event.get("reward_risk"),
                "last_updated_at": event.get("placed_at") or event.get("created_at"),
            },
        )
        action = str(event.get("action") or "").upper()
        pos["latest_order_ids"].append(event.get("sandbox_order_id"))
        pos["latest_qavorel_order_ids"].append(event.get("qavorel_order_id"))
        if action == "BUY":
            prior_qty = int(pos["net_quantity"])
            prior_cost = prior_qty * float(pos["average_buy_price"] or 0)
            new_qty = prior_qty + quantity
            pos["quantity_bought"] += quantity
            pos["net_quantity"] = new_qty
            pos["average_buy_price"] = round((prior_cost + quantity * price) / new_qty, 2) if new_qty else 0.0
            pos["last_buy_price"] = price
            pos["latest_status"] = "long"
            for key in (
                "source_section",
                "setup_type",
                "readiness_at_entry",
                "entry_timing_label",
                "entry_price_quality",
                "quote_provider",
                "quote_status",
                "plan_source",
                "quantity_mode",
                "fill_status",
                "fill_assumption",
                "target_1",
                "target_2",
                "invalidation",
                "reward_risk",
            ):
                if event.get(key) not in {None, ""}:
                    pos[key] = event.get(key)
        elif action == "SELL":
            sell_qty = min(quantity, int(pos["net_quantity"]))
            pos["quantity_sold"] += sell_qty
            pos["net_quantity"] = int(pos["net_quantity"]) - sell_qty
            pos["last_sell_price"] = price
            pos["realized_paper_pnl"] = round(float(pos["realized_paper_pnl"]) + sell_qty * (price - float(pos["average_buy_price"] or 0)), 2)
            pos["latest_status"] = "closed" if int(pos["net_quantity"]) <= 0 else "reduced"
        pos["last_updated_at"] = event.get("placed_at") or event.get("created_at") or _now()
    output = []
    for pos in positions.values():
        pos["eligible_to_sell"] = int(pos["net_quantity"] or 0) > 0
        if len(set(str(v) for v in pos["latest_order_ids"] if v)) < len([v for v in pos["latest_order_ids"] if v]):
            pos["notes"].append("E*TRADE sandbox order ID repeated; local Qavorel ledger is source of truth.")
        pos["latest_order_ids"] = [v for v in pos["latest_order_ids"][-5:] if v]
        pos["latest_qavorel_order_ids"] = [v for v in pos["latest_qavorel_order_ids"][-5:] if v]
        output.append(pos)
    output.sort(key=lambda item: item["ticker"])
    return output


def _bootstrap_events_from_latest_orders() -> list[dict[str, Any]]:
    if not LATEST_ORDERS_JSON.exists():
        return []
    try:
        payload = json.loads(LATEST_ORDERS_JSON.read_text(encoding="utf-8"))
    except Exception:
        return []
    orders = payload.get("orders") if isinstance(payload, dict) else []
    if not isinstance(orders, list):
        return []
    rows: list[dict[str, Any]] = []
    for order in orders:
        if not isinstance(order, dict):
            continue
        ticket = order.get("ticket") if isinstance(order.get("ticket"), dict) else {}
        if not ticket:
            continue
        rows.append(
            {
                "qavorel_order_id": order.get("qavorel_order_id") or new_qavorel_order_id(),
                "client_order_id": order.get("client_order_id") or (order.get("preview_request") or {}).get("client_order_id"),
                "sandbox_order_id": order.get("order_id"),
                "broker_order_id": order.get("order_id"),
                "environment": "sandbox",
                "action": str(ticket.get("order_action") or "BUY").upper(),
                "ticker": ticket.get("ticker"),
                "quantity": ticket.get("quantity"),
                "limit_price": ticket.get("limit_price"),
                "preview_id": order.get("preview_id"),
                "preview_status": order.get("preview_status"),
                "place_status": order.get("place_status"),
                "cancel_status": order.get("cancel_status"),
                "source_section": ticket.get("source_section"),
                "created_at": payload.get("generated_at") or _now(),
                "placed_at": payload.get("generated_at") if order.get("place_status") == "succeeded" else None,
                "canceled_at": payload.get("generated_at") if order.get("cancel_status") == "succeeded" else None,
                "broker_response_redacted": order.get("place_response"),
                "production_endpoint_used": False,
                "live_order_placed": False,
            }
        )
    if rows:
        OUT.mkdir(parents=True, exist_ok=True)
        _atomic_write_text(
            LEDGER_JSON,
            json.dumps({"events": redact(rows), **brand_metadata(), "generated_at": _now(), "source": "bootstrap_latest_sandbox_paper_orders"}, indent=2, sort_keys=True) + "\n",
        )
        _atomic_write_text(LEDGER_JSONL, "\n".join(json.dumps(redact(row), sort_keys=True) for row in rows) + "\n")
    return rows


def write_positions_outputs() -> dict[str, str]:
    with ledger_lock(exclusive=True):
        return _write_positions_outputs_unlocked()


def _write_positions_outputs_unlocked() -> dict[str, str]:
    OUT.mkdir(parents=True, exist_ok=True)
    positions = compute_positions(_read_ledger_events_unlocked())
    payload = {**brand_metadata(), "generated_at": _now(), "positions": positions}
    _atomic_write_text(POSITIONS_JSON, json.dumps(redact(payload), indent=2, sort_keys=True) + "\n")
    _atomic_write_text(POSITIONS_HTML, render_positions_html(payload))
    return {"json": str(POSITIONS_JSON), "html": str(POSITIONS_HTML)}


def render_positions_html(payload: dict[str, Any]) -> str:
    rows = ""
    for pos in payload.get("positions", []):
        rows += (
            "<tr>"
            f"<td>{html.escape(str(pos.get('ticker') or ''))}</td>"
            f"<td>{html.escape(str(pos.get('net_quantity') or 0))}</td>"
            f"<td>{_money(pos.get('average_buy_price'))}</td>"
            f"<td>{_money(pos.get('last_buy_price'))}</td>"
            f"<td>{_money(pos.get('last_sell_price'))}</td>"
            f"<td>{_money(pos.get('realized_paper_pnl'))}</td>"
            f"<td>{html.escape(str(pos.get('latest_status') or ''))}</td>"
            f"<td>{html.escape(str(bool(pos.get('eligible_to_sell'))))}</td>"
            f"<td>{html.escape('; '.join(str(v) for v in pos.get('notes', [])))}</td>"
            "</tr>"
        )
    rows = rows or "<tr><td colspan='9'>No sandbox paper positions.</td></tr>"
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Sandbox Paper Positions</title>"
        "<style>body{font-family:Arial,sans-serif;margin:28px;color:#111827}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left}</style>"
        f"</head><body><h1>{PRODUCT_BRAND} Sandbox Paper Positions</h1>"
        "<table><thead><tr><th>Ticker</th><th>Net Qty</th><th>Avg Buy</th><th>Last Buy</th><th>Last Sell</th><th>Realized PnL</th><th>Status</th><th>Eligible To Sell</th><th>Notes</th></tr></thead>"
        f"<tbody>{rows}</tbody></table></body></html>"
    )


def _money(value: Any) -> str:
    if value in {None, ""}:
        return ""
    try:
        return f"${float(value):.2f}"
    except (TypeError, ValueError):
        return html.escape(str(value))


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
