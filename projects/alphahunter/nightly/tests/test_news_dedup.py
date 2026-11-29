from projects.alphahunter.nightly.news.news_dedup import deduplicate_news
from projects.alphahunter.nightly.news.news_types import NormalizedNewsItem


def test_news_dedup_removes_duplicate_urls():
    rows = [
        NormalizedNewsItem(news_id="1", ticker="TEST", title="Same story", url="https://example.com/a"),
        NormalizedNewsItem(news_id="2", ticker="TEST", title="Different title", url="https://example.com/a"),
    ]
    assert len(deduplicate_news(rows)) == 1


def test_news_dedup_removes_duplicate_titles():
    rows = [
        NormalizedNewsItem(news_id="1", ticker="TEST", title="Same Story!"),
        NormalizedNewsItem(news_id="2", ticker="TEST", title="same story"),
    ]
    assert len(deduplicate_news(rows)) == 1

