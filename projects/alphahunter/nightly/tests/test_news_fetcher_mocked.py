import json
from types import SimpleNamespace

from projects.alphahunter.nightly.news.news_fetcher import collect_news_tickers, fetch_news_for_tickers


class FakeClient:
    def __init__(self, fail=False):
        self.fail = fail

    def get_stock_news(self, ticker, limit=10):
        if self.fail:
            return SimpleNamespace(success=False, error_message_sanitized="mock failure", data=None)
        return SimpleNamespace(
            success=True,
            data=[{"title": f"{ticker} launches platform", "publishedDate": "2026-05-31", "symbol": ticker, "url": f"https://example.com/{ticker}"}],
        )


def test_news_fetcher_uses_mocked_fmp_data(tmp_path, monkeypatch):
    monkeypatch.setenv("ALPHAHUNTER_FMP_API_KEY", "fake-key")
    warnings = []
    news, status = fetch_news_for_tickers(["TEST"], {"limits": {"max_news_per_ticker": 5}, "provider_priority": ["fmp"]}, client=FakeClient(), warnings=warnings, errors=[])
    assert len(news) == 1
    assert news[0].ticker == "TEST"
    assert status["providers_used"] == ["fmp"]


def test_news_fetcher_handles_provider_failure(monkeypatch):
    monkeypatch.setenv("ALPHAHUNTER_FMP_API_KEY", "fake-key")
    errors = []
    news, status = fetch_news_for_tickers(["TEST"], {"limits": {"max_news_per_ticker": 5}, "provider_priority": ["fmp"]}, client=FakeClient(fail=True), warnings=[], errors=errors)
    assert news == []
    assert status["provider_failure_count"] == 1
    assert errors


def test_collect_news_tickers_from_brain_and_review_queue(tmp_path):
    brain_path = tmp_path / "brain.json"
    review_path = tmp_path / "review.json"
    brain_path.write_text(json.dumps([{"ticker": "AAA", "company_name": "A Co"}]), encoding="utf-8")
    review_path.write_text(json.dumps([{"ticker": "BBB", "priority_score": 90}]), encoding="utf-8")
    tickers, contexts = collect_news_tickers({"input_files": {"brain_v2_top_25_json": str(brain_path), "review_queue_json": str(review_path)}, "limits": {"max_tickers": 10}}, [])
    assert tickers == ["AAA", "BBB"]
    assert contexts["BBB"]["review_queue_priority"] == 90

