import json
from types import SimpleNamespace

from projects.alphahunter.nightly.news.news_integration import load_catalyst_metadata, run_news
from projects.alphahunter.nightly.run import main as nightly_main


class FakeClient:
    def get_stock_news(self, ticker, limit=10):
        return SimpleNamespace(
            success=True,
            data=[
                {
                    "title": f"{ticker} awarded multi-year contract for AI data center infrastructure",
                    "text": "Customer deployment includes accelerated computing infrastructure.",
                    "site": "Example Wire",
                    "publishedDate": "2026-05-31",
                    "url": f"https://example.com/{ticker}",
                    "symbol": ticker,
                }
            ],
        )


def test_news_integration_writes_outputs(tmp_path, monkeypatch):
    monkeypatch.setenv("ALPHAHUNTER_FMP_API_KEY", "fake-key")
    brain_path = tmp_path / "brain.json"
    brain_path.write_text(json.dumps([{"ticker": "TEST", "company_name": "Test Systems", "brain_v2": {"brain_v2_rank": 1, "brain_v2_score": 88}, "signals": {"relative_volume_30d": 2.1}}]), encoding="utf-8")
    config_path = tmp_path / "news_config.json"
    config_path.write_text(
        json.dumps(
            {
                "news_system_name": "test_news",
                "enabled": True,
                "provider_priority": ["fmp"],
                "input_files": {"brain_v2_top_25_json": str(brain_path), "provider_config_file": "missing.json"},
                "output": {
                    "news_dir": str(tmp_path),
                    "latest_news_json": str(tmp_path / "latest_news.json"),
                    "latest_catalysts_json": str(tmp_path / "latest_catalysts.json"),
                    "latest_news_summary_json": str(tmp_path / "latest_news_summary.json"),
                    "latest_news_report_md": str(tmp_path / "latest_news_report.md"),
                },
                "limits": {"max_tickers": 10, "max_news_per_ticker": 5, "max_catalysts_per_ticker": 5},
                "classification": {"minimum_relevance_score": 0.35, "minimum_materiality_score": 0.40},
                "scoring": {"max_catalyst_score": 10},
            }
        ),
        encoding="utf-8",
    )
    result = run_news(config_path, client=FakeClient())
    assert result["summary"]["catalyst_count"] >= 1
    assert (tmp_path / "latest_news_summary.json").exists()
    assert load_catalyst_metadata(tmp_path / "latest_catalysts.json")["TEST"]


def test_news_failure_does_not_crash_scanner_path(tmp_path, monkeypatch):
    monkeypatch.setenv("ALPHAHUNTER_FMP_API_KEY", "fake-key")
    config_path = tmp_path / "news_config.json"
    config_path.write_text(
        json.dumps(
            {
                "news_system_name": "test_news",
                "enabled": True,
                "provider_priority": ["fmp"],
                "input_files": {"brain_v2_top_25_json": str(tmp_path / "missing.json")},
                "output": {
                    "news_dir": str(tmp_path),
                    "latest_news_json": str(tmp_path / "latest_news.json"),
                    "latest_catalysts_json": str(tmp_path / "latest_catalysts.json"),
                    "latest_news_summary_json": str(tmp_path / "latest_news_summary.json"),
                    "latest_news_report_md": str(tmp_path / "latest_news_report.md"),
                },
                "limits": {"max_tickers": 10, "max_news_per_ticker": 5, "max_catalysts_per_ticker": 5},
                "classification": {"minimum_relevance_score": 0.35, "minimum_materiality_score": 0.40},
                "scoring": {"max_catalyst_score": 10},
            }
        ),
        encoding="utf-8",
    )
    result = run_news(config_path, client=FakeClient())
    assert result["summary"]["tickers_requested"] == 0


def test_runner_news_only_mode_writes_outputs(tmp_path, monkeypatch):
    monkeypatch.delenv("ALPHAHUNTER_FMP_API_KEY", raising=False)
    config_path = tmp_path / "news_config.json"
    config_path.write_text(
        json.dumps(
            {
                "news_system_name": "test_news",
                "enabled": True,
                "provider_priority": ["fmp"],
                "input_files": {"brain_v2_top_25_json": str(tmp_path / "missing.json")},
                "output": {
                    "news_dir": str(tmp_path),
                    "latest_news_json": str(tmp_path / "latest_news.json"),
                    "latest_catalysts_json": str(tmp_path / "latest_catalysts.json"),
                    "latest_news_summary_json": str(tmp_path / "latest_news_summary.json"),
                    "latest_news_report_md": str(tmp_path / "latest_news_report.md"),
                },
                "limits": {"max_tickers": 10, "max_news_per_ticker": 5, "max_catalysts_per_ticker": 5},
                "classification": {"minimum_relevance_score": 0.35, "minimum_materiality_score": 0.40},
                "scoring": {"max_catalyst_score": 10},
            }
        ),
        encoding="utf-8",
    )
    assert nightly_main(["--news-only", "--news-config", str(config_path)]) == 0
    assert (tmp_path / "latest_news_report.md").exists()
