"""User-facing rounding policy for Qavorel levels."""

from __future__ import annotations

from typing import Any

from .decision_types import PrecisionPolicy


LEVEL_KEYS = [
    "current_price",
    "ideal_entry_low",
    "ideal_entry_high",
    "target_1",
    "target_2",
    "invalidation_level",
    "tactical_invalidation",
    "structural_invalidation",
]


def build_precision_policy(candidate: dict[str, Any], *, high_volatility: bool = False) -> PrecisionPolicy:
    price = _num(candidate.get("current_price") or candidate.get("final_quote_price") or candidate.get("last_price")) or 0.0
    increment = _increment(price, high_volatility=high_volatility)
    levels: dict[str, str] = {}
    corrected = False
    for key in LEVEL_KEYS:
        value = _num(candidate.get(key))
        if value is None:
            continue
        rounded = round_to_increment(value, increment)
        levels[key] = _money(rounded, increment)
        if abs(rounded - value) > 0.00001:
            corrected = True
    return PrecisionPolicy(
        rounding_mode="high_volatility" if high_volatility else "normal",
        price_increment=increment,
        high_volatility=high_volatility,
        false_precision_corrected=corrected,
        user_facing_levels=levels,
        warnings=["False precision rounded for polished output."] if corrected else [],
    )


def round_to_increment(value: float, increment: float) -> float:
    return round(round(value / increment) * increment, 2)


def display_price(value: Any, policy: PrecisionPolicy | dict[str, Any] | None = None, key: str | None = None) -> str:
    if key and isinstance(policy, PrecisionPolicy) and key in policy.user_facing_levels:
        return policy.user_facing_levels[key]
    if key and isinstance(policy, dict) and key in policy.get("user_facing_levels", {}):
        return str(policy["user_facing_levels"][key])
    number = _num(value)
    if number is None:
        return "Unavailable"
    increment = policy.price_increment if isinstance(policy, PrecisionPolicy) else float((policy or {}).get("price_increment") or _increment(number, high_volatility=False)) if isinstance(policy, dict) else _increment(number, high_volatility=False)
    return _money(round_to_increment(number, increment), increment)


def _increment(price: float, *, high_volatility: bool) -> float:
    if price >= 100:
        return 0.5 if high_volatility else 0.1
    if price >= 10:
        return 0.25 if high_volatility else 0.05
    return 0.05 if high_volatility else 0.01


def _money(value: float, increment: float) -> str:
    decimals = 2 if increment < 1 else 0
    return f"${value:,.{decimals}f}"


def _num(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None
