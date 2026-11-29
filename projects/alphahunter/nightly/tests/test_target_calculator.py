from projects.alphahunter.nightly.research_plans.research_plan_types import EntryZone, InvalidationLevel, PriceLevelContext, SetupClassification
from projects.alphahunter.nightly.research_plans.target_calculator import calculate_targets

from research_plan_test_helpers import config


def test_target_calculator_creates_r_multiple_targets(tmp_path):
    cfg = config(tmp_path)
    levels = PriceLevelContext(ticker="ABC", current_price=100, nearest_resistance=105, bollinger_high=110, high_52w=120)
    targets = calculate_targets(levels, EntryZone(ideal_entry_mid=100), InvalidationLevel(invalidation_level=95), SetupClassification("Balanced Setup", ""), cfg)
    assert targets.target_1 > 100
    assert targets.target_2 > targets.target_1
    assert targets.stretch_target >= targets.target_2

