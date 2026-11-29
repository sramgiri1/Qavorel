from datetime import datetime, timezone

from projects.alphahunter.nightly.news.news_normalizer import normalize_news_item


def test_news_normalizer_normalizes_fmp_news():
    item = normalize_news_item(
        "NVDA",
        {"title": "Nvidia launches platform", "text": "Summary", "site": "FMP", "publishedDate": "2026-05-30 10:00:00", "url": "https://example.com", "symbol": "NVDA"},
        source_provider="fmp",
        source_endpoint="stock_news",
        fetched_at="2026-05-31T00:00:00Z",
        now=datetime(2026, 5, 31, tzinfo=timezone.utc),
    )
    assert item.ticker == "NVDA"
    assert item.publisher == "FMP"
    assert item.url == "https://example.com"
    assert item.age_days is not None


def test_news_normalizer_handles_missing_url():
    item = normalize_news_item(
        "AMD",
        {"title": "AMD wins customer", "publishedDate": "2026-05-31"},
        source_provider="fmp",
        source_endpoint="stock_news",
        fetched_at="2026-05-31T00:00:00Z",
    )
    assert "missing_url" in item.warnings

