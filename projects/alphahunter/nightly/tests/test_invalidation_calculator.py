from projects.alphahunter.nightly.research_plans.invalidation_calculator import calculate_invalidation
from projects.alphahunter.nightly.research_plans.research_plan_types import EntryZone, PriceLevelContext, SetupClassification

from research_plan_test_helpers import config


def test_invalidation_calculator_keeps_level_below_entry(tmp_path):
    cfg = config(tmp_path)
    levels = PriceLevelContext(ticker="ABC", current_price=100, atr_14=2, recent_swing_low=94, sma_50=95, donchian_low=93)
    invalidation = calculate_invalidation(levels, EntryZone(ideal_entry_low=98, ideal_entry_mid=100), SetupClassification("Balanced Setup", ""), {}, cfg)
    assert invalidation.invalidation_level < 98

