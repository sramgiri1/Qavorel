from projects.alphahunter.nightly.news.news_relevance import score_materiality, score_relevance
from projects.alphahunter.nightly.news.news_types import NormalizedNewsItem


def test_news_relevance_scores_ticker_matched_news_higher():
    matched = NormalizedNewsItem(news_id="1", ticker="TEST", title="TEST launches product", normalized_symbols=["TEST"], catalyst_categories=["product_launch"], publisher="Wire", age_days=1)
    unrelated = NormalizedNewsItem(news_id="2", ticker="TEST", title="Other company update", normalized_symbols=["OTHER"], age_days=20)
    assert score_relevance(matched, "Test Systems") > score_relevance(unrelated, "Test Systems")


def test_news_materiality_uses_category_defaults():
    item = NormalizedNewsItem(news_id="1", ticker="TEST", title="TEST awarded contract", catalyst_categories=["customer_win_contract"], relevance_score=0.8, age_days=1)
    rules = {"categories": [{"category_name": "customer_win_contract", "materiality_default": 0.65}]}
    assert score_materiality(item, rules) >= 0.65

