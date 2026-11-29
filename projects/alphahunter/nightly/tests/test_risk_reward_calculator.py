from projects.alphahunter.nightly.research_plans.research_plan_types import EntryZone, InvalidationLevel, TargetLevels
from projects.alphahunter.nightly.research_plans.risk_reward_calculator import calculate_risk_reward


def test_risk_reward_calculator_works_and_handles_invalid_risk():
    profile = calculate_risk_reward(EntryZone(ideal_entry_mid=100), InvalidationLevel(invalidation_level=95), TargetLevels(target_1=105, target_2=110, stretch_target=115))
    assert profile.risk_per_share == 5
    assert profile.reward_risk_target_2 == 2
    invalid = calculate_risk_reward(EntryZone(ideal_entry_mid=100), InvalidationLevel(invalidation_level=101), TargetLevels(target_1=105))
    assert invalid.warnings

