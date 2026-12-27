"""Mark-to-market daily-loss and drawdown halt that trips the runtime kill switch."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.broker.broker_audit import write_audit_event


OUT = Path("projects/alphahunter/output/trading/risk")
KILL_SWITCH_PATH = OUT / "runtime_kill_switch.json"
EQUITY_STATE_PATH = OUT / "equity_state.json"

DEFAULT_MAX_DAILY_LOSS = 200.0
DEFAULT_MAX_DRAWDOWN_PCT = 0.10


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _today() -> str:
    try:
        from zoneinfo import ZoneInfo

        return datetime.now(ZoneInfo("America/New_York")).date().isoformat()
    except Exception:
        return datetime.now(timezone.utc).date().isoformat()


def runtime_kill_switch_tripped() -> bool:
    if not KILL_SWITCH_PATH.exists():
        return False
    try:
        payload = json.loads(KILL_SWITCH_PATH.read_text(encoding="utf-8"))
    except Exception:
        return True
    return bool(payload.get("tripped"))


def trip_kill_switch(reason: str, *, details: dict[str, Any] | None = None) -> dict[str, Any]:
    OUT.mkdir(parents=True, exist_ok=True)
    payload = {
        "tripped": True,
        "reason": reason,
        "tripped_at": _now(),
        "details": details or {},
    }
    KILL_SWITCH_PATH.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    write_audit_event("runtime_kill_switch_tripped", status="blocked", details=payload)
    from projects.alphahunter.broker.broker_alerts import ALERT_KILL_SWITCH, emit_broker_alert

    emit_broker_alert(ALERT_KILL_SWITCH, message=reason, details=payload)
    return payload


def clear_kill_switch() -> None:
    if KILL_SWITCH_PATH.exists():
        KILL_SWITCH_PATH.unlink()


def _read_equity_state() -> dict[str, Any]:
    if not EQUITY_STATE_PATH.exists():
        return {}
    try:
        payload = json.loads(EQUITY_STATE_PATH.read_text(encoding="utf-8"))
        return payload if isinstance(payload, dict) else {}
    except Exception:
        return {}


def _write_equity_state(payload: dict[str, Any]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    EQUITY_STATE_PATH.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def mark_to_market_equity(
    positions: list[dict[str, Any]],
    quotes: dict[str, dict[str, Any]] | None = None,
    *,
    cash: float = 0.0,
) -> float:
    quotes = quotes or {}
    total = float(cash or 0.0)
    for pos in positions:
        ticker = str(pos.get("ticker") or "").upper()
        qty = float(pos.get("quantity") or pos.get("net_quantity") or 0)
        quote = quotes.get(ticker) or {}
        price = quote.get("last_price") or pos.get("market_price") or pos.get("average_price") or pos.get("average_buy_price") or 0
        total += qty * float(price or 0)
    return round(total, 2)


def evaluate_risk_halt(
    *,
    equity: float,
    config: dict[str, Any] | None = None,
    cash: float | None = None,
) -> dict[str, Any]:
    cfg = config or {}
    limits = cfg.get("limits") if isinstance(cfg.get("limits"), dict) else cfg
    max_daily_loss = float(limits.get("max_daily_loss_notional", DEFAULT_MAX_DAILY_LOSS))
    max_drawdown_pct = float(limits.get("max_drawdown_pct", DEFAULT_MAX_DRAWDOWN_PCT))
    today = _today()
    state = _read_equity_state()
    if state.get("session_date") != today:
        state = {
            "session_date": today,
            "starting_equity": float(equity),
            "peak_equity": float(equity),
            "last_equity": float(equity),
        }
    start = float(state.get("starting_equity") or equity)
    peak = max(float(state.get("peak_equity") or equity), float(equity))
    daily_pnl = float(equity) - start
    drawdown_pct = 0.0 if peak <= 0 else max(0.0, (peak - float(equity)) / peak)
    breached = []
    if daily_pnl <= -abs(max_daily_loss):
        breached.append("max_daily_loss_notional")
    if drawdown_pct >= abs(max_drawdown_pct):
        breached.append("max_drawdown_pct")
    state.update({"peak_equity": peak, "last_equity": float(equity), "updated_at": _now(), "cash": cash})
    _write_equity_state(state)
    result = {
        "equity": float(equity),
        "starting_equity": start,
        "peak_equity": peak,
        "daily_pnl": round(daily_pnl, 2),
        "drawdown_pct": round(drawdown_pct, 6),
        "breached": breached,
        "halted": bool(breached) or runtime_kill_switch_tripped(),
        "session_date": today,
    }
    if breached:
        trip_kill_switch("risk_halt", details=result)
        result["halted"] = True
    return result
