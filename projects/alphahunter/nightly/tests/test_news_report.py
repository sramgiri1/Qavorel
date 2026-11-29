import json

from projects.alphahunter.nightly.news.news_report import NEWS_DISCLAIMER, contains_banned_language, write_news_outputs


def test_news_report_json_and_markdown_are_written(tmp_path):
    config = {
        "news_system_name": "test_news",
        "input_files": {},
        "output": {
            "news_dir": str(tmp_path),
            "latest_news_json": str(tmp_path / "latest_news.json"),
            "latest_catalysts_json": str(tmp_path / "latest_catalysts.json"),
            "latest_news_summary_json": str(tmp_path / "latest_news_summary.json"),
            "latest_news_report_md": str(tmp_path / "latest_news_report.md"),
        },
    }
    payload = {
        "generated_at": "2026-05-31T12:00:00Z",
        "news_items": [{"ticker": "TEST", "title": "TEST launches platform", "url": "https://example.com"}],
        "catalysts": [{"ticker": "TEST", "category": "product_launch", "sentiment_label": "positive", "title": "TEST launches platform", "relevance_score": 0.8, "materiality_score": 0.5, "catalyst_score_impact": 2.0, "risk_score_impact": 0}],
        "provider_status": {"providers_attempted": ["fmp"], "providers_used": ["fmp"]},
        "summary": {
            "generated_at": "2026-05-31T12:00:00Z",
            "tickers_requested": 1,
            "tickers_with_news": 1,
            "unique_news_items": 1,
            "catalyst_count": 1,
            "positive_catalyst_count": 1,
            "risk_catalyst_count": 0,
            "manual_review_count": 0,
            "provider_status": {"providers_attempted": ["fmp"], "providers_used": ["fmp"]},
            "provider_failure_count": 0,
            "catalyst_counts_by_category": {"product_launch": 1},
            "warnings": [],
            "errors": [],
        },
    }
    paths = write_news_outputs(payload, config)
    assert (tmp_path / "latest_news.json").exists()
    assert (tmp_path / "latest_news_report.md").exists()
    assert "latest_news_summary_json" in paths
    assert json.loads((tmp_path / "latest_catalysts.json").read_text())["catalysts"][0]["ticker"] == "TEST"


def test_news_recommendation_language_checker_allows_required_disclaimer_only():
    assert not contains_banned_language(NEWS_DISCLAIMER)
    assert contains_banned_language("This will outperform.")

