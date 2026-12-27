"""Block same-day exits unless emergency rules pass."""

from __future__ import annotations

from projects.alphahunter.broker.broker_audit import write_audit_event

from .emergency_exit_policy import validate_emergency_exit
from .market_calendar import trading_date_iso
from .trade_types import EmergencyExitRequest, TradeLifecycleState


def can_exit_position(
    state: TradeLifecycleState,
    *,
    today: str | None = None,
    emergency_request: EmergencyExitRequest | None = None,
    config: dict | None = None,
) -> tuple[bool, list[str]]:
    cfg = config or {}
    today_value = today or trading_date_iso()
    if state.entry_date == today_value and not cfg.get("same_day_exit", {}).get("allowed", False):
        if not emergency_request:
            write_audit_event("exit_blocked_same_day", status="blocked", details={"ticker": state.ticker, "entry_date": state.entry_date})
            return False, ["same_day_exit_blocked"]
        ok, errors = validate_emergency_exit(emergency_request, cfg)
        if not ok:
            write_audit_event("emergency_exit_requested", status="blocked", details=emergency_request.to_dict())
            return False, errors
        return True, []
    return True, []

