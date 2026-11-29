from projects.alphahunter.nightly.news.news_types import CatalystRecord, NormalizedNewsItem


def test_news_types_serialize_correctly():
    item = NormalizedNewsItem(news_id="n1", ticker="TEST", title="Test launches platform")
    assert item.to_dict()["ticker"] == "TEST"
    catalyst = CatalystRecord(
        catalyst_id="c1",
        ticker="TEST",
        company_name="Test Inc",
        generated_at="2026-05-31T12:00:00Z",
        category="product_launch",
        sentiment_label="positive",
        title="Test launches platform",
        summary="",
        publisher="Example",
        published_at="2026-05-31T00:00:00Z",
        url="",
        age_days=0,
        relevance_score=0.8,
        materiality_score=0.5,
        catalyst_score_impact=2.0,
        risk_score_impact=0.0,
    )
    assert catalyst.to_dict()["category"] == "product_launch"

