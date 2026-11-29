from projects.alphahunter.nightly.research_plans.research_plan_types import PriceHistoryBundle, PriceLevelContext, SetupClassification
from projects.alphahunter.nightly.research_plans.thesis_builder import build_main_risk_bullets, build_thesis_bullets


def test_thesis_builder_creates_buy_and_sell_review_bullets():
    buy = build_thesis_bullets({"signal": "BUY"}, SetupClassification("Breakout Watch", ""), {"technical_confirmation_label": "Positive Technical Confirmation"}, {"sector_group": "Software"})
    assert any("Positive directional" in item for item in buy)
    sell = build_thesis_bullets({"signal": "SELL_REVIEW"}, SetupClassification("Deterioration Review", ""), {}, {})
    assert any("Deterioration" in item for item in sell)
    risks = build_main_risk_bullets({"risk_flags": ["negative_free_cash_flow"]}, {}, PriceHistoryBundle("ABC", is_fresh=True))
    assert any("Negative free cash flow" in item for item in risks)

