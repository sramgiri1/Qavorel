"""Local source-of-truth ledger for Finnhub paper trades.

This ledger is separate from the E*TRADE sandbox paper ledger.
"""

from __future__ import annotations

import fcntl
import json
import os
import tempfile
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from projects.alphahunter.broker.broker_redaction import redact
from projects.alphahunter.branding.brand import brand_metadata

OUT = Path("projects/alphahunter/output/trading/finnhub_paper")
LEDGER_JSON = OUT / "finnhub_paper_ledger.json"
LEDGER_JSONL = OUT / "finnhub_paper_ledger.jsonl"
POSITIONS_JSON = OUT / "finnhub_paper_positions.json"
META_JSON = OUT / "finnhub_paper_meta.json"


class PaperLedgerError(RuntimeError):
    """Raised when the Finnhub paper ledger cannot be read."""


def new_paper_order_id() -> str:
    return f"qavorel-fhpaper-{uuid.uuid4()}"


def _lock_path() -> Path:
    return Path(OUT) / "finnhub_paper_ledger.lock"


@contextmanager
def ledger_lock(*, exclusive: bool = True) -> Iterator[None]:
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


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def read_ledger_events(*, fail_closed: bool = False) -> list[dict[str, Any]]:
    try:
        with ledger_lock(exclusive=False):
            return _read_ledger_events_unlocked()
    except Exception as exc:
        if fail_closed:
            raise PaperLedgerError(f"Finnhub paper ledger could not be read: {type(exc).__name__}: {exc}") from exc
        return []


def _read_ledger_events_unlocked() -> list[dict[str, Any]]:
    path = Path(LEDGER_JSON)
    if not path.exists():
        jsonl = Path(LEDGER_JSONL)
        if not jsonl.exists():
            return []
        rows = []
        for line in jsonl.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            item = json.loads(line)
            if isinstance(item, dict):
                rows.append(item)
        return rows
    payload = json.loads(path.read_text(encoding="utf-8"))
    events = payload.get("events") if isinstance(payload, dict) else payload
    if not isinstance(events, list):
        raise PaperLedgerError("Finnhub paper ledger JSON is invalid.")
    return [item for item in events if isinstance(item, dict)]


def append_ledger_event(event: dict[str, Any]) -> dict[str, Any]:
    payload = {
        "qavorel_order_id": event.get("qavorel_order_id") or new_paper_order_id(),
        "created_at": event.get("created_at") or _now(),
        "environment": "finnhub_paper",
        "broker": "none",
        "etrade_called": False,
        "production_endpoint_used": False,
        "live_order_placed": False,
        **event,
    }
    safe = redact(payload)
    with ledger_lock(exclusive=True):
        rows = _read_ledger_events_unlocked()
        rows.append(safe)
        _atomic_write_text(
            Path(LEDGER_JSON),
            json.dumps({"events": rows, **brand_metadata(), "generated_at": _now(), "environment": "finnhub_paper"}, indent=2, sort_keys=True) + "\n",
        )
        with Path(LEDGER_JSONL).open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(safe, sort_keys=True) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        _write_positions_unlocked()
    return safe


def compute_positions(*, fail_closed: bool = False) -> list[dict[str, Any]]:
    events = read_ledger_events(fail_closed=fail_closed)
    return positions_from_events(events)


def positions_from_events(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    positions: dict[str, dict[str, Any]] = {}
    for event in events:
        if str(event.get("fill_status") or "") not in {"filled", "partial"} and str(event.get("place_status") or "") != "succeeded":
            continue
        ticker = str(event.get("ticker") or "").upper()
        quantity = int(float(event.get("filled_quantity") or event.get("quantity") or 0))
        price = float(event.get("average_fill_price") or event.get("fill_price") or 0)
        if not ticker or quantity <= 0 or price <= 0:
            continue
        pos = positions.setdefault(
            ticker,
            {
                "ticker": ticker,
                "quantity_bought": 0,
                "quantity_sold": 0,
                "net_quantity": 0,
                "average_buy_price": 0.0,
                "realized_pnl": 0.0,
                "target_1": event.get("target_1"),
                "target_2": event.get("target_2"),
                "invalidation": event.get("invalidation"),
                "entry_date": None,
                "opened_at": None,
                "source_section": event.get("source_section"),
                "quote_provider": event.get("quote_provider") or "finnhub",
                "simulated": True,
                "pnl_label": "simulated_finnhub_paper",
            },
        )
        action = str(event.get("action") or "").upper()
        if action == "BUY":
            prior_qty = int(pos["net_quantity"])
            prior_cost = prior_qty * float(pos["average_buy_price"] or 0)
            new_qty = prior_qty + quantity
            pos["quantity_bought"] += quantity
            pos["net_quantity"] = new_qty
            pos["average_buy_price"] = round((prior_cost + quantity * price) / new_qty, 4) if new_qty else 0.0
            pos["opened_at"] = pos.get("opened_at") or event.get("placed_at") or event.get("created_at")
            pos["entry_date"] = pos.get("entry_date") or str(event.get("session_date") or "")[:10] or None
            for key in ("target_1", "target_2", "invalidation", "source_section"):
                if event.get(key) not in {None, ""}:
                    pos[key] = event.get(key)
        elif action == "SELL":
            sell_qty = min(quantity, int(pos["net_quantity"]))
            pos["quantity_sold"] += sell_qty
            pos["net_quantity"] = int(pos["net_quantity"]) - sell_qty
            pos["realized_pnl"] = round(float(pos["realized_pnl"]) + sell_qty * (price - float(pos["average_buy_price"] or 0)), 4)
        pos["last_updated_at"] = event.get("placed_at") or event.get("created_at")
    output = []
    for pos in positions.values():
        pos["eligible_to_sell"] = int(pos["net_quantity"] or 0) > 0
        output.append(pos)
    output.sort(key=lambda item: item["ticker"])
    return output


def open_positions(*, fail_closed: bool = False) -> list[dict[str, Any]]:
    return [pos for pos in compute_positions(fail_closed=fail_closed) if int(pos.get("net_quantity") or 0) > 0]


def closed_trades(*, fail_closed: bool = False) -> list[dict[str, Any]]:
    events = read_ledger_events(fail_closed=fail_closed)
    buys: dict[str, list[dict[str, Any]]] = {}
    closed: list[dict[str, Any]] = []
    for event in events:
        ticker = str(event.get("ticker") or "").upper()
        action = str(event.get("action") or "").upper()
        if action == "BUY":
            buys.setdefault(ticker, []).append(event)
        elif action == "SELL":
            buy = (buys.get(ticker) or [{}])[-1]
            qty = int(float(event.get("filled_quantity") or event.get("quantity") or 0))
            entry = float(buy.get("average_fill_price") or buy.get("fill_price") or 0)
            exit_price = float(event.get("average_fill_price") or event.get("fill_price") or 0)
            closed.append(
                {
                    "ticker": ticker,
                    "quantity": qty,
                    "entry_price": entry,
                    "exit_price": exit_price,
                    "realized_pnl": round(qty * (exit_price - entry), 4),
                    "exit_reason": event.get("exit_reason"),
                    "opened_at": buy.get("placed_at") or buy.get("created_at"),
                    "closed_at": event.get("placed_at") or event.get("created_at"),
                    "entry_quote_timestamp": buy.get("quote_timestamp"),
                    "exit_quote_timestamp": event.get("quote_timestamp"),
                }
            )
    return closed


def load_meta() -> dict[str, Any]:
    path = Path(META_JSON)
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return payload if isinstance(payload, dict) else {}


def save_meta(updates: dict[str, Any]) -> dict[str, Any]:
    with ledger_lock(exclusive=True):
        current = load_meta()
        current.update(updates)
        current["updated_at"] = _now()
        current.update(brand_metadata())
        _atomic_write_text(Path(META_JSON), json.dumps(redact(current), indent=2, sort_keys=True) + "\n")
        return current


def _write_positions_unlocked() -> None:
    positions = positions_from_events(_read_ledger_events_unlocked())
    _atomic_write_text(
        Path(POSITIONS_JSON),
        json.dumps({"positions": positions, **brand_metadata(), "generated_at": _now()}, indent=2, sort_keys=True) + "\n",
    )
