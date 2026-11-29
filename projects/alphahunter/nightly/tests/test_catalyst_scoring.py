from projects.alphahunter.nightly.news.catalyst_scoring import score_catalyst
from projects.alphahunter.nightly.news.news_types import NormalizedNewsItem


def test_catalyst_scoring_positive_impact_for_positive_catalyst():
    item = NormalizedNewsItem(news_id="n", ticker="TEST", title="contract", catalyst_categories=["customer_win_contract"], relevance_score=0.8, materiality_score=0.7, sentiment_label="positive", age_days=1)
    positive, risk = score_catalyst(item, {"max_catalyst_score": 10})
    assert positive > 0
    assert risk == 0


def test_catalyst_scoring_risk_penalty_for_risk_catalyst():
    item = NormalizedNewsItem(news_id="n", ticker="TEST", title="lawsuit", catalyst_categories=["legal_regulatory_risk"], relevance_score=0.8, materiality_score=0.8, sentiment_label="negative", age_days=1, manual_review_required=True)
    positive, risk = score_catalyst(item, {"max_catalyst_score": 10})
    assert positive == 0
    assert risk < 0


def test_catalyst_scoring_clamps_values():
    item = NormalizedNewsItem(news_id="n", ticker="TEST", title="guidance", catalyst_categories=["guidance_positive"], relevance_score=1, materiality_score=1, sentiment_label="positive", age_days=0)
    positive, risk = score_catalyst(item, {"max_catalyst_score": 3, "freshness_bonus_max": 20, "volume_confirmation_bonus": 20, "breakout_confirmation_bonus": 20}, volume_confirmation=True, breakout_confirmation=True)
    assert positive == 3
    assert risk == 0

