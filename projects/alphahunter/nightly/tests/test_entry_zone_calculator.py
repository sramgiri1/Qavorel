from projects.alphahunter.nightly.research_plans.entry_zone_calculator import calculate_entry_zone
from projects.alphahunter.nightly.research_plans.research_plan_types import PriceLevelContext, SetupClassification

from research_plan_test_helpers import config


def _levels():
    return PriceLevelContext(ticker="ABC", current_price=100, atr_14=2, nearest_resistance=101, nearest_support=96, sma_20=98, vwap=97, bollinger_mid=98, low_20d=95, recent_swing_low=94, donchian_high=102)


def test_entry_zone_calculator_creates_breakout_pullback_retest_and_balanced(tmp_path):
    cfg = config(tmp_path)
    assert calculate_entry_zone(_levels(), SetupClassification("Breakout Watch", ""), {}, cfg).entry_style == "Breakout Entry"
    assert calculate_entry_zone(_levels(), SetupClassification("Pullback Setup", ""), {}, cfg).entry_style == "Pullback Entry"
    assert calculate_entry_zone(_levels(), SetupClassification("Retest Setup", ""), {}, cfg).entry_style == "Retest Entry"
    assert calculate_entry_zone(_levels(), SetupClassification("Balanced Setup", ""), {}, cfg).entry_style == "Balanced Entry"

