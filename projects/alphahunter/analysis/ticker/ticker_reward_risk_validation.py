"""Reward/risk self-consistency checks for ticker analysis."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class RewardRiskCell:
    label: str
    entry: float | None
    target: float | None
    stop: float | None
    rr: float | None
    basis: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class RewardRiskValidation:
    status: str
    displayed_rr: float | None
    recomputed_displayed_rr: float | None
    displayed_rr_basis: str
    active_setup_variant: str
    active_entry_basis: str
    setup_variant_action: str
    setup_variant_warning: str | None = None
    setup_variant_rr_table: list[dict[str, Any]] = field(default_factory=list)
    calculation_errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def rr(entry: float | None, target: float | None, stop: float | None) -> float | None:
    if entry is None or target is None or stop is None:
        return None
    risk = entry - stop
    reward = target - entry
    if risk <= 0 or reward <= 0:
        return None
    return round(reward / risk, 2)


def validate_reward_risk(setup: dict[str, Any], semantics: dict[str, Any] | None = None) -> RewardRiskValidation:
    current = _num(setup.get("current_price"))
    entry_low = _num(setup.get("ideal_entry_low"))
    entry_high = _num(setup.get("ideal_entry_high"))
    entry_mid = ((entry_low + entry_high) / 2) if entry_low is not None and entry_high is not None else None
    target_1 = _num(setup.get("target_1"))
    target_2 = _num(setup.get("target_2"))
    tactical_stop = _num(setup.get("tactical_invalidation") or setup.get("tactical_stop"))
    structural_stop = _num(setup.get("structural_invalidation") or setup.get("invalidation_level"))
    breakout = _num(setup.get("breakout_trigger"))
    external = setup.get("external_levels") if isinstance(setup.get("external_levels"), list) else []
    trendline = _external_price(external, "trendline_entry")
    pivot = _external_price(external, "pivot") or _external_price(external, "buy_point") or _external_price(external, "double_bottom_buy_point")

    table: list[RewardRiskCell] = []
    for label, entry in [
        ("Current price", current),
        ("Entry low", entry_low),
        ("Entry high", entry_high),
        ("Entry midpoint", entry_mid),
        ("Breakout trigger", breakout),
        ("Trendline entry", trendline),
        ("Pivot entry", pivot),
    ]:
        for target_label, target in [("Target 1", target_1), ("Target 2", target_2)]:
            table.append(RewardRiskCell(f"{label} to {target_label}", entry, target, tactical_stop, rr(entry, target, tactical_stop), "tactical_stop"))
    for target_label, target in [("Target 1", target_1), ("Target 2", target_2)]:
        table.append(RewardRiskCell(f"Current price to {target_label} structural", current, target, structural_stop, rr(current, target, structural_stop), "structural_invalidation"))

    displayed = _num(setup.get("reward_risk_from_current"))
    rr_framework = (semantics or {}).get("reward_risk_framework", {}) if isinstance((semantics or {}).get("reward_risk_framework"), dict) else {}
    basis = str(rr_framework.get("displayed_rr_basis") or setup.get("reward_risk_basis") or "tactical_stop")
    recomputed = rr(current, target_1, tactical_stop if basis != "structural_invalidation" else structural_stop)
    errors: list[str] = []
    warnings: list[str] = []
    if displayed is not None and recomputed is not None and _mismatch(displayed, recomputed):
        errors.append(f"reward_risk_mismatch: displayed {displayed} vs recomputed {recomputed} using {basis}")
    if basis == "structural_invalidation":
        warnings.append("Displayed R/R uses structural invalidation; tactical R/R must remain separate.")
    if tactical_stop is None:
        warnings.append("Tactical stop unavailable; tactical reward/risk is n/m.")

    active_variant, entry_basis, action, variant_warning = classify_setup_variant(setup)
    status = "failed" if errors else "warning" if warnings else "passed"
    return RewardRiskValidation(
        status=status,
        displayed_rr=displayed,
        recomputed_displayed_rr=recomputed,
        displayed_rr_basis=basis,
        active_setup_variant=active_variant,
        active_entry_basis=entry_basis,
        setup_variant_action=action,
        setup_variant_warning=variant_warning,
        setup_variant_rr_table=[item.to_dict() for item in table],
        calculation_errors=errors,
        warnings=warnings,
    )


def classify_setup_variant(setup: dict[str, Any], *, entry_zone_near_pct: float = 0.5) -> tuple[str, str, str, str | None]:
    current = _num(setup.get("current_price"))
    low = _num(setup.get("ideal_entry_low"))
    high = _num(setup.get("ideal_entry_high"))
    breakout = _num(setup.get("breakout_trigger"))
    if current is None or low is None or high is None:
        return "unknown", "unavailable", "Setup validation required", "Missing current price or entry zone."
    tolerance = max(high * (entry_zone_near_pct / 100.0), 0.01)
    if low <= current <= high:
        return "pullback_entry_zone", "current_price", "Entry zone active", None
    if current > high and current <= high + tolerance:
        return "pullback_entry_zone", "entry_zone_high_edge", "Entry-zone edge / near active entry zone", None
    if breakout is not None and current >= breakout:
        return "breakout", "breakout_trigger", "Breakout active", None
    if current > high:
        return "pullback_entry_zone", "wait_for_pullback", "Wait for pullback", "Current price is above the entry-zone high."
    return "pullback_entry_zone", "trigger_pending", "Trigger pending", "Current price is below the preferred entry zone."


def _mismatch(displayed: float, recomputed: float) -> bool:
    absolute = abs(displayed - recomputed)
    relative = absolute / abs(recomputed) if recomputed else 0
    return absolute > 0.10 or relative > 0.10


def _external_price(levels: list[Any], level_type: str) -> float | None:
    for item in levels:
        if not isinstance(item, dict):
            continue
        if str(item.get("level_type") or "") == level_type:
            return _num(item.get("price"))
    return None


def _num(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number:
        return None
    return number
