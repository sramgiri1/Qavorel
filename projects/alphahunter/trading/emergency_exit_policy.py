"""Emergency same-day exit policy."""

from __future__ import annotations

from .trade_types import EmergencyExitRequest


def validate_emergency_exit(request: EmergencyExitRequest, config: dict) -> tuple[bool, list[str]]:
    policy = config.get("same_day_exit", {})
    errors: list[str] = []
    if not policy.get("emergency_exit_allowed", True):
        errors.append("emergency_exit_disabled")
    allowed = set(policy.get("allowed_emergency_reasons", []))
    if request.reason_code not in allowed:
        errors.append("invalid_emergency_reason")
    if policy.get("manual_confirmation_required", True):
        expected = f"CONFIRM EMERGENCY EXIT {request.ticker.upper()} {request.reason_code}"
        if request.manual_confirmation != expected:
            errors.append("manual_confirmation_required")
    return not errors, errors

