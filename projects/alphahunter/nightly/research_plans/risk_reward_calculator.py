"""Risk/reward calculations for research plan cards."""

from __future__ import annotations

from typing import Any

from .research_plan_types import EntryZone, InvalidationLevel, RiskRewardProfile, TargetLevels


def calculate_risk_reward(entry: EntryZone, invalidation: InvalidationLevel, targets: TargetLevels) -> RiskRewardProfile:
    mid = _num(entry.ideal_entry_mid)
    inv = _num(invalidation.invalidation_level)
    if mid is None or inv is None:
        return RiskRewardProfile(warnings=["Risk/reward unavailable because entry or invalidation is missing."])
    risk = mid - inv
    if risk <= 0:
        return RiskRewardProfile(risk_per_share=round(risk, 2), warnings=["Risk per share is not positive."])
    profile = RiskRewardProfile(risk_per_share=round(risk, 2))
    for attr, target_attr, rr_attr, reward_attr in [
        ("target_1", "target_1", "reward_risk_target_1", "reward_to_target_1"),
        ("target_2", "target_2", "reward_risk_target_2", "reward_to_target_2"),
        ("stretch_target", "stretch_target", "reward_risk_stretch", "reward_to_stretch_target"),
    ]:
        target = _num(getattr(targets, target_attr))
        if target is None:
            continue
        reward = target - mid
        setattr(profile, reward_attr, round(reward, 2))
        setattr(profile, rr_attr, round(reward / risk, 2))
    return profile


def _num(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None

