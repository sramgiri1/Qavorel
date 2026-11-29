"""Reward/risk calculations by stop type."""

from __future__ import annotations

from typing import Any

from .decision_types import RewardRiskFramework, StopFramework


def build_reward_risk_framework(candidate: dict[str, Any], stop_framework: StopFramework) -> RewardRiskFramework:
    current = _num(candidate.get("current_price") or candidate.get("final_quote_price") or candidate.get("last_price"))
    target_1 = _num(candidate.get("target_1"))
    target_2 = _num(candidate.get("target_2"))
    rr = RewardRiskFramework()
    if current is None:
        rr.warnings.append("Current price missing; R/R unavailable.")
        return rr
    tactical = stop_framework.tactical_stop
    swing = stop_framework.swing_invalidation
    structural = stop_framework.structural_invalidation
    if tactical.level is not None:
        rr.rr_to_target_1_tactical = _rr(current, tactical.level, target_1)
        rr.rr_to_target_2_tactical = _rr(current, tactical.level, target_2)
    if swing.level is not None:
        rr.rr_to_target_1_swing = _rr(current, swing.level, target_1)
        rr.rr_to_target_2_swing = _rr(current, swing.level, target_2)
    if structural.level is not None:
        rr.rr_to_target_1_structural = _rr(current, structural.level, target_1)
        rr.rr_to_target_2_structural = _rr(current, structural.level, target_2)
    if tactical.valid_for_execution:
        rr.displayed_rr = rr.rr_to_target_1_tactical
        rr.displayed_rr_basis = "tactical_stop"
    elif swing.valid_for_execution:
        rr.displayed_rr = rr.rr_to_target_1_swing
        rr.displayed_rr_basis = "swing_invalidation"
    elif structural.level is not None:
        rr.displayed_rr = rr.rr_to_target_1_structural
        rr.displayed_rr_basis = "structural_invalidation"
        rr.warnings.append("Structural R/R is research context only; swing R/R unavailable.")
    if rr.displayed_rr is None:
        rr.rr_action = "R/R unavailable - valid stop missing"
    elif rr.displayed_rr_basis == "structural_invalidation":
        rr.rr_action = "Weak R/R - tactical stop needed"
    elif rr.displayed_rr < 1.5:
        rr.rr_action = "Weak R/R"
    else:
        rr.rr_action = "R/R acceptable for setup review"
    return rr


def _rr(current: float | None, stop: float | None, target: float | None) -> float | None:
    if current is None or stop is None or target is None:
        return None
    risk = current - stop
    reward = target - current
    if risk <= 0 or reward <= 0:
        return None
    return round(reward / risk, 2)


def _num(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None
