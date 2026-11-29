"""Reward/risk matrix calculations from multiple reference prices."""

from __future__ import annotations

from typing import Any


def apply_reward_risk_matrix(card: dict[str, Any]) -> dict[str, Any]:
    updated = dict(card)
    invalidation = _num(updated.get("invalidation_level"))
    target_1 = _num(updated.get("target_1"))
    target_2 = _num(updated.get("target_2"))
    references = {
        "entry_low": _num(updated.get("ideal_entry_low")),
        "entry_mid": _num(updated.get("ideal_entry_mid")),
        "entry_high": _num(updated.get("ideal_entry_high")),
        "current_price": _num(updated.get("current_price")),
        "trigger_price": _num(updated.get("trigger_price")),
    }
    for name, price in references.items():
        key_name = "current_price" if name == "current_price" else name
        updated[f"rr_from_{key_name}_to_target_1"] = _rr(price, invalidation, target_1)
        updated[f"rr_from_{key_name}_to_target_2"] = _rr(price, invalidation, target_2)
    rr2_values = {name: updated.get(f"rr_from_{'current_price' if name == 'current_price' else name}_to_target_2") for name in references}
    valid = {name: value for name, value in rr2_values.items() if isinstance(value, (int, float))}
    updated["best_rr_reference"] = _display_ref(max(valid, key=valid.get)) if valid else ""
    updated["worst_rr_reference"] = _display_ref(min(valid, key=valid.get)) if valid else ""
    current_rr = updated.get("rr_from_current_price_to_target_2")
    entry_rr = updated.get("rr_from_entry_mid_to_target_2")
    updated["current_price_rr_label"] = _label(current_rr)
    updated["entry_zone_rr_label"] = _label(entry_rr)
    warning = ""
    if _label(current_rr) in {"Weak", "Not favorable", "Invalid"} and _label(entry_rr) in {"Attractive", "Acceptable"}:
        warning = "Best plan: wait for entry zone. Current price does not offer the same reward/risk."
    elif _num(updated.get("target_1")) is not None and _num(updated.get("current_price")) is not None and _num(updated.get("target_1")) < _num(updated.get("current_price")):
        warning = "Target is measured from planned entry, not current price."
    updated["reward_risk_warning"] = warning
    return updated


def reward_risk_bullets(card: dict[str, Any]) -> list[str]:
    bullets = [
        f"Entry zone R/R: {card.get('entry_zone_rr_label', 'Unknown')}.",
        f"Current price R/R: {card.get('current_price_rr_label', 'Unknown')}.",
    ]
    if card.get("rr_from_entry_mid_to_target_2") is not None:
        bullets.append(f"Planned entry to Target 2: {float(card['rr_from_entry_mid_to_target_2']):.2f}R.")
    if card.get("rr_from_current_price_to_target_2") is not None:
        bullets.append(f"Current price to Target 2: {float(card['rr_from_current_price_to_target_2']):.2f}R.")
    if card.get("reward_risk_warning"):
        bullets.append(str(card["reward_risk_warning"]))
    return bullets


def _rr(reference: float | None, invalidation: float | None, target: float | None) -> float | None:
    if reference is None or invalidation is None or target is None:
        return None
    risk = reference - invalidation
    reward = target - reference
    if risk <= 0 or reward <= 0:
        return None
    return round(reward / risk, 2)


def _label(value: Any) -> str:
    number = _num(value)
    if number is None:
        return "Invalid"
    if number >= 2.0:
        return "Attractive"
    if number >= 1.5:
        return "Acceptable"
    if number >= 1.0:
        return "Weak"
    return "Not favorable"


def _display_ref(value: str) -> str:
    return value.replace("_", " ").title()


def _num(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None
