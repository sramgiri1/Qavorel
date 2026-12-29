"""Safety validation for smart profile execution modes."""

from __future__ import annotations

from argparse import Namespace
from typing import Any

from .profile_types import SmartProfile


BLOCKED_ORDER_VALUES = {
    "order_type": {"MARKET"},
    "price_type": {"MARKET"},
    "order_action": {"SELL_SHORT", "SHORT"},
}
PLACE_ENABLE_KEYS = {
    "allow_live_place",
    "allow_production_place",
    "production_place_allowed",
    "production_endpoint_allowed",
    "live_order_place_allowed",
    "live_place_allowed",
}


def validate_profile_safety(profile: SmartProfile, args: Namespace, overrides: dict[str, Any]) -> tuple[list[str], list[dict[str, Any]]]:
    errors: list[str] = []
    blocked: list[dict[str, Any]] = []
    if profile.locked or profile.execution_mode in {"live_canary_locked", "live_place_locked"}:
        errors.append(profile.lock_reason or "Live trading profiles are locked in this build.")
    if not profile.locked and (getattr(args, "confirm_live_canary", False) or getattr(args, "confirm_live_place", False)):
        errors.append("Live trading profiles are locked in this build.")
    for key, value in overrides.items():
        key_norm = key.replace("-", "_")
        if key_norm in profile.blocked_overrides:
            blocked.append({"key": key_norm, "value": value, "reason": "override is blocked by profile"})
        if key_norm in BLOCKED_ORDER_VALUES and str(value).upper() in BLOCKED_ORDER_VALUES[key_norm]:
            blocked.append({"key": key_norm, "value": value, "reason": "market/short order override blocked"})
        if key_norm in PLACE_ENABLE_KEYS and bool(value):
            blocked.append({"key": key_norm, "value": value, "reason": "production/live place override blocked"})
    if profile.execution_mode in {"sandbox_preview", "sandbox_place"}:
        if getattr(args, "etrade_quote_env", "production") == "production" and bool(getattr(args, "sandbox_paper_ready_now", False)):
            # Quote env can be production for market data, but order env must remain sandbox.
            pass
        if overrides.get("broker_environment") in {"production", "production_live"}:
            blocked.append({"key": "broker_environment", "value": overrides.get("broker_environment"), "reason": "sandbox profile cannot use production broker environment"})
    if profile.execution_mode == "finnhub_paper" or profile.profile_name in {"paper-5", "paper-refresh", "paper-performance"}:
        if bool(getattr(args, "sandbox_paper_ready_now", False)) or bool(getattr(args, "confirm_sandbox_batch_place", False)):
            errors.append("Finnhub paper profiles cannot place E*TRADE sandbox orders.")
        if bool(getattr(args, "etrade_market_data", False)) and not bool(getattr(args, "disable_etrade_market_data", False)):
            blocked.append({"key": "etrade_market_data", "value": True, "reason": "Finnhub paper mode cannot use E*TRADE market data"})
        if overrides.get("broker_environment") in {"sandbox", "production", "production_live"}:
            blocked.append({"key": "broker_environment", "value": overrides.get("broker_environment"), "reason": "Finnhub paper mode has no broker environment"})
    if profile.execution_mode == "production_preview":
        if bool(getattr(args, "confirm_sandbox_batch_place", False)) or bool(getattr(args, "confirm_sandbox_sell", False)):
            errors.append("prod-preview-1 cannot place sandbox orders.")
        if bool(getattr(args, "sandbox_paper_ready_now", False)):
            blocked.append({"key": "sandbox_paper_ready_now", "value": True, "reason": "production preview profile cannot place sandbox orders"})
    for item in blocked:
        errors.append(f"Blocked profile override: {item['key']}={item['value']} ({item['reason']})")
    return errors, blocked


def confirmation_missing(profile: SmartProfile, args: Namespace) -> list[str]:
    missing: list[str] = []
    for name, required in profile.confirmation_requirements.items():
        if required and not bool(getattr(args, name, False)):
            missing.append(name)
    return missing
