"""Run-unique E*TRADE clientOrderId helpers and persistence."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .etrade_order_payloads import sanitize_client_order_id

DEFAULT_STORE_PATH = Path("projects/alphahunter/output/broker/etrade/client_order_ids.json")


def build_run_unique_client_order_id(
    *,
    run_id: str,
    ticker: str,
    side: str = "BUY",
    attempt: int = 1,
) -> str:
    material = f"{run_id}|{str(ticker).upper()}|{str(side).upper()}|{int(attempt)}"
    digest = hashlib.sha256(material.encode("utf-8")).hexdigest().upper()
    ticker_part = "".join(ch for ch in str(ticker).upper() if ch.isalnum())[:4] or "EQ"
    side_part = "B" if str(side).upper().startswith("B") else "S"
    attempt_part = f"{int(attempt) % 100:02d}"
    raw = f"QV{ticker_part}{side_part}{attempt_part}{digest}"
    return sanitize_client_order_id(raw)


def persist_client_order_id(
    client_order_id: str,
    *,
    run_id: str,
    ticker: str,
    side: str,
    attempt: int,
    store_path: str | Path | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    path = Path(store_path or DEFAULT_STORE_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = _read_store(path)
    record = {
        "client_order_id": sanitize_client_order_id(client_order_id),
        "run_id": run_id,
        "ticker": str(ticker).upper(),
        "side": str(side).upper(),
        "attempt": int(attempt),
        "persisted_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "status": "pending_submit",
    }
    if extra:
        record.update(extra)
    payload[record["client_order_id"]] = record
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return record


def mark_client_order_status(client_order_id: str, status: str, *, store_path: str | Path | None = None, extra: dict[str, Any] | None = None) -> None:
    path = Path(store_path or DEFAULT_STORE_PATH)
    payload = _read_store(path)
    key = sanitize_client_order_id(client_order_id)
    record = dict(payload.get(key) or {"client_order_id": key})
    record["status"] = status
    if extra:
        record.update(extra)
    payload[key] = record
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def load_client_order_record(client_order_id: str, *, store_path: str | Path | None = None) -> dict[str, Any] | None:
    payload = _read_store(Path(store_path or DEFAULT_STORE_PATH))
    record = payload.get(sanitize_client_order_id(client_order_id))
    return dict(record) if isinstance(record, dict) else None


def _read_store(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}
