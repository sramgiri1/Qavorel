import json
from pathlib import Path
from urllib.error import HTTPError, URLError

import pytest

from projects.alphahunter.nightly.news_catalysts.alpha_vantage_news_provider import normalize_alpha_vantage_news
from projects.alphahunter.nightly.news_catalysts.finnhub_company_news_provider import FinnhubCompanyNewsProvider, normalize_finnhub_company_news, resolve_finnhub_api_key
from projects.alphahunter.nightly.news_catalysts.fmp_stock_news_provider import normalize_fmp_stock_news
from projects.alphahunter.nightly.news_catalysts.marketaux_news_provider import MarketauxNewsProvider, normalize_marketaux_news, resolve_marketaux_api_key
from projects.alphahunter.nightly.news_catalysts.marketaux_capability_probe import run_marketaux_capability_probe
from projects.alphahunter.nightly.news_catalysts import news_gate as news_gate_module
from projects.alphahunter.nightly.news_catalysts import news_provider_router as router_module
from projects.alphahunter.nightly.news_catalysts import news_integration
from projects.alphahunter.nightly.news_catalysts.news_integration import apply_news_gate_to_sp500_payload
from projects.alphahunter.nightly.news_catalysts.news_classifier import classify_text
from projects.alphahunter.nightly.news_catalysts.news_config import NewsCatalystConfig
from projects.alphahunter.nightly.news_catalysts.news_gate import apply_summary_to_candidate, summarize_ticker_news
from projects.alphahunter.nightly.news_catalysts.news_types import NewsCatalystEvent


class FakeHTTPResponse:
    def __init__(self, payload, status=200):
        self.payload = payload
        self.status = status
        self.code = status
        self.headers = {"content-type": "application/json"}

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def read(self):
        return json.dumps(self.payload).encode("utf-8")


def test_fmp_stock_news_provider_parses_mocked_response():
    rows = [{"symbol": "AAPL", "title": "Apple announces buyback", "site": "FMP", "publishedDate": "2026-06-03T12:00:00Z"}]
    events = normalize_fmp_stock_news(rows, "AAPL")
    assert len(events) == 1
    assert events[0].headline == "Apple announces buyback"


def test_finnhub_company_news_provider_parses_mocked_response():
    rows = [{"headline": "Apple beats estimates", "source": "Reuters", "datetime": 1780497600, "url": "https://example.test"}]
    events = normalize_finnhub_company_news(rows, "AAPL")
    assert len(events) == 1
    assert events[0].provider == "finnhub"
    assert events[0].source == "Reuters"


def test_finnhub_api_key_resolution_prefers_qavorel(monkeypatch):
    monkeypatch.setattr(
        "projects.alphahunter.nightly.news_catalysts.finnhub_company_news_provider.get_env",
        lambda name: {"QAVOREL_FINNHUB_API_KEY": "qav-key", "FINNHUB_API_KEY": "fallback-key"}.get(name),
    )
    assert resolve_finnhub_api_key({}) == "qav-key"


def test_finnhub_api_key_resolution_uses_fallback(monkeypatch):
    monkeypatch.setattr(
        "projects.alphahunter.nightly.news_catalysts.finnhub_company_news_provider.get_env",
        lambda name: {"FINNHUB_API_KEY": "fallback-key"}.get(name),
    )
    assert resolve_finnhub_api_key({}) == "fallback-key"


def test_marketaux_api_key_resolution_prefers_qavorel(monkeypatch):
    monkeypatch.setattr(
        "projects.alphahunter.nightly.news_catalysts.marketaux_news_provider.get_env",
        lambda name: {"QAVOREL_MARKETAUX_API_KEY": "qav-marketaux", "MARKETAUX_API_KEY": "fallback-marketaux"}.get(name),
    )
    assert resolve_marketaux_api_key({}) == "qav-marketaux"


def test_marketaux_api_key_resolution_uses_fallback(monkeypatch):
    monkeypatch.setattr(
        "projects.alphahunter.nightly.news_catalysts.marketaux_news_provider.get_env",
        lambda name: {"MARKETAUX_API_KEY": "fallback-marketaux"}.get(name),
    )
    assert resolve_marketaux_api_key({}) == "fallback-marketaux"


def test_finnhub_missing_key_returns_not_configured(monkeypatch):
    monkeypatch.setattr("projects.alphahunter.nightly.news_catalysts.finnhub_company_news_provider.get_env", lambda name: None)
    provider = FinnhubCompanyNewsProvider({"finnhub_api_key": ""})
    provider.api_key = ""
    events, diag = provider.fetch("AAPL")
    assert events == []
    assert diag["provider_status"] == "not_configured"


def test_marketaux_missing_key_returns_not_configured(monkeypatch):
    monkeypatch.setattr("projects.alphahunter.nightly.news_catalysts.marketaux_news_provider.get_env", lambda name: None)
    provider = MarketauxNewsProvider({"marketaux_api_key": ""})
    provider.api_key = ""
    events, diag = provider.fetch("AAPL")
    assert events == []
    assert diag["provider_status"] == "not_configured"


def _patch_marketaux_probe_outputs(monkeypatch, tmp_path):
    for name, value in {
        "OUTPUT_DIR": tmp_path / "marketaux",
        "PROBE_JSON": tmp_path / "marketaux/latest_marketaux_capability_probe.json",
        "PROBE_HTML": tmp_path / "marketaux/latest_marketaux_capability_probe.html",
        "CAPABILITIES_JSON": tmp_path / "marketaux/latest_marketaux_capabilities.json",
    }.items():
        monkeypatch.setattr(f"projects.alphahunter.nightly.news_catalysts.marketaux_capability_probe.{name}", value)


def test_marketaux_capability_probe_detects_missing_key(monkeypatch, tmp_path):
    _patch_marketaux_probe_outputs(monkeypatch, tmp_path)
    monkeypatch.setattr("projects.alphahunter.nightly.news_catalysts.marketaux_news_provider.get_env", lambda name: None)
    payload = run_marketaux_capability_probe(symbol="AAPL")
    caps = payload["capabilities"]
    assert caps["api_key_present"] is False
    assert caps["recommended_mode"] == "disabled"
    assert caps["last_probe_status"] == "not_configured"


def test_marketaux_capability_probe_detects_generic_and_symbol_success(monkeypatch, tmp_path):
    _patch_marketaux_probe_outputs(monkeypatch, tmp_path)
    monkeypatch.setattr("projects.alphahunter.nightly.news_catalysts.marketaux_news_provider.get_env", lambda name: "key" if name == "QAVOREL_MARKETAUX_API_KEY" else None)
    responses = iter([FakeHTTPResponse({"data": [{"title": "Generic"}]}), FakeHTTPResponse(_marketaux_payload())])
    monkeypatch.setattr("projects.alphahunter.nightly.news_catalysts.marketaux_capability_probe.urllib.request.urlopen", lambda url, timeout: next(responses))
    payload = run_marketaux_capability_probe(symbol="AAPL")
    caps = payload["capabilities"]
    assert caps["generic_news_available"] is True
    assert caps["symbol_news_available"] is True
    assert caps["recommended_mode"] == "symbol_focused"
    assert (tmp_path / "marketaux/latest_marketaux_capabilities.json").exists()


def test_marketaux_capability_probe_detects_generic_only_restricted_symbol(monkeypatch, tmp_path):
    _patch_marketaux_probe_outputs(monkeypatch, tmp_path)
    monkeypatch.setattr("projects.alphahunter.nightly.news_catalysts.marketaux_news_provider.get_env", lambda name: "key" if name == "QAVOREL_MARKETAUX_API_KEY" else None)

    def fake_open(url, timeout):
        if "symbols=" not in url:
            return FakeHTTPResponse({"data": [{"title": "Generic"}]})
        raise HTTPError(url, 403, "Restricted", {}, None)

    monkeypatch.setattr("projects.alphahunter.nightly.news_catalysts.marketaux_capability_probe.urllib.request.urlopen", fake_open)
    payload = run_marketaux_capability_probe(symbol="AAPL")
    caps = payload["capabilities"]
    assert caps["generic_news_available"] is True
    assert caps["symbol_news_available"] is False
    assert caps["symbol_probe_status"] == "endpoint_access_restricted"
    assert caps["recommended_mode"] == "generic_only"


@pytest.mark.parametrize(
    ("status_code", "expected"),
    [(402, "usage_limit_reached"), (429, "rate_limited")],
)
def test_marketaux_capability_probe_detects_limit_status(monkeypatch, tmp_path, status_code, expected):
    _patch_marketaux_probe_outputs(monkeypatch, tmp_path)
    monkeypatch.setattr("projects.alphahunter.nightly.news_catalysts.marketaux_news_provider.get_env", lambda name: "key" if name == "QAVOREL_MARKETAUX_API_KEY" else None)

    def fail(url, timeout):
        raise HTTPError(url, status_code, expected, {}, None)

    monkeypatch.setattr("projects.alphahunter.nightly.news_catalysts.marketaux_capability_probe.urllib.request.urlopen", fail)
    payload = run_marketaux_capability_probe(symbol="AAPL")
    assert payload["capabilities"]["last_probe_status"] == expected
    assert payload["capabilities"]["recommended_mode"] == "fallback_only"


def test_mocked_finnhub_success_fetches_headline(monkeypatch, tmp_path):
    monkeypatch.setattr("projects.alphahunter.nightly.news_catalysts.finnhub_company_news_provider.get_env", lambda name: "key" if name == "QAVOREL_FINNHUB_API_KEY" else None)
    monkeypatch.setattr(
        "projects.alphahunter.nightly.news_catalysts.finnhub_company_news_provider.OUTPUT_DIR",
        tmp_path / "finnhub",
    )
    monkeypatch.setattr(
        "projects.alphahunter.nightly.news_catalysts.finnhub_company_news_provider.ROOT_OUTPUT_DIR",
        tmp_path,
    )
    monkeypatch.setattr(
        "projects.alphahunter.nightly.news_catalysts.finnhub_company_news_provider.RAW_JSON",
        tmp_path / "finnhub/latest_finnhub_news_raw.json",
    )
    monkeypatch.setattr(
        "projects.alphahunter.nightly.news_catalysts.finnhub_company_news_provider.NORMALIZED_JSON",
        tmp_path / "finnhub/latest_finnhub_news_normalized.json",
    )
    monkeypatch.setattr(
        "projects.alphahunter.nightly.news_catalysts.finnhub_company_news_provider.PROVIDER_STATUS_JSON",
        tmp_path / "finnhub/latest_finnhub_news_provider_status.json",
    )
    monkeypatch.setattr(
        "projects.alphahunter.nightly.news_catalysts.finnhub_company_news_provider.PROVIDER_STATUS_HTML",
        tmp_path / "finnhub/latest_finnhub_news_provider_status.html",
    )
    monkeypatch.setattr(
        "projects.alphahunter.nightly.news_catalysts.finnhub_company_news_provider.DIAGNOSTICS_JSON",
        tmp_path / "latest_finnhub_diagnostics.json",
    )
    monkeypatch.setattr(
        "projects.alphahunter.nightly.news_catalysts.finnhub_company_news_provider.DIAGNOSTICS_HTML",
        tmp_path / "latest_finnhub_diagnostics.html",
    )
    monkeypatch.setattr(
        "projects.alphahunter.nightly.news_catalysts.finnhub_company_news_provider.urllib.request.urlopen",
        lambda url, timeout: FakeHTTPResponse([{"headline": "Apple announces buyback", "source": "Reuters", "datetime": 1780497600, "url": "https://example.test"}]),
    )
    provider = FinnhubCompanyNewsProvider({})
    events, diag = provider.fetch("AAPL")
    assert diag["provider_status"] == "succeeded"
    assert events[0].headline == "Apple announces buyback"
    assert (tmp_path / "finnhub/latest_finnhub_news_provider_status.html").exists()
    assert "key" not in (tmp_path / "finnhub/latest_finnhub_news_raw.json").read_text()


def _marketaux_payload(title="Apple announces buyback", sentiment=0.48, match=91.5):
    return {
        "data": [
            {
                "uuid": "article-1",
                "title": title,
                "description": "Apple authorizes additional repurchases.",
                "snippet": "Apple authorizes additional repurchases.",
                "url": "https://example.test/aapl",
                "image_url": "https://example.test/image.jpg",
                "language": "en",
                "published_at": "2026-06-03T12:00:00Z",
                "source": "ExampleWire",
                "relevance_score": 0.89,
                "entities": [
                    {
                        "symbol": "AAPL",
                        "name": "Apple Inc.",
                        "exchange": "XNAS",
                        "country": "us",
                        "type": "equity",
                        "industry": "Technology",
                        "match_score": match,
                        "sentiment_score": sentiment,
                    }
                ],
            }
        ]
    }


def test_marketaux_normalizer_parses_article_and_entity_sentiment():
    events = normalize_marketaux_news(_marketaux_payload(), "AAPL", limit=3)
    assert len(events) == 1
    assert events[0].provider == "marketaux"
    assert events[0].headline == "Apple announces buyback"
    assert events[0].provider_sentiment_score == 0.48
    assert events[0].match_score == 91.5
    assert events[0].sentiment_label == "positive"


def test_marketaux_hard_risk_overrides_provider_positive_sentiment():
    events = normalize_marketaux_news(_marketaux_payload(title="Apple announces secondary offering", sentiment=0.9), "AAPL", limit=3)
    assert events[0].sentiment_label == "negative"
    assert events[0].severity == "severe"
    assert events[0].category == "dilution"


def test_earnings_news_gate_skips_early_blocked_candidates(monkeypatch):
    seen = {}

    def fake_gate(candidates, *, config, provider_config=None, context="final_candidates"):
        seen["tickers"] = [item["ticker"] for item in candidates]
        for item in candidates:
            item["latest_news_checked"] = True
            item["news_gate_status"] = "passed"
            item["catalyst_risk_label"] = "No Recent Material News"
        return {
            "generated_at": "2026-06-03T12:00:00Z",
            "mode": "news_catalyst_gate",
            "context": context,
            "provider_mode": config.provider_mode,
            "attempted": True,
            "config": config.to_dict(),
            "summaries": {},
            "events_by_ticker": {},
            "diagnostics": [],
            "provider_routing": {},
            "rerank": [],
            "news_provider_calls_made": len(candidates),
        }

    monkeypatch.setattr(news_integration, "run_news_catalyst_gate_for_candidates", fake_gate)
    monkeypatch.setattr(news_integration, "write_news_outputs", lambda payload, output_dir: {})
    monkeypatch.setattr(news_integration, "build_news_quality", lambda payload: {"status": "passed"})
    analysis = {
        "candidates": [
            {"ticker": "AAPL", "eligible_for_news_check": True},
            {"ticker": "LOWP", "eligible_for_news_check": False, "final_action": "blocked_low_price"},
        ],
        "diagnostics": {},
    }
    news_integration.apply_news_gate_to_earnings_analysis(analysis, config=NewsCatalystConfig(enabled=True))
    assert seen["tickers"] == ["AAPL"]
    blocked = analysis["candidates"][1]
    assert blocked["latest_news_checked"] is False
    assert blocked["news_gate_status"] == "not_checked_early_block"
    assert blocked["news_check_status"] == "not_checked_early_block"
    assert analysis["diagnostics"]["news_catalyst_gate"]["news_skipped_early_block_count"] == 1


def test_mocked_marketaux_success_fetches_headline(monkeypatch, tmp_path):
    monkeypatch.setattr("projects.alphahunter.nightly.news_catalysts.marketaux_news_provider.get_env", lambda name: "market-key" if name == "QAVOREL_MARKETAUX_API_KEY" else None)
    for name, value in {
        "OUTPUT_DIR": tmp_path / "marketaux",
        "ROOT_OUTPUT_DIR": tmp_path,
        "RAW_JSON": tmp_path / "marketaux/latest_marketaux_news_raw.json",
        "NORMALIZED_JSON": tmp_path / "marketaux/latest_marketaux_news_normalized.json",
        "PROVIDER_STATUS_JSON": tmp_path / "marketaux/latest_marketaux_provider_status.json",
        "PROVIDER_STATUS_HTML": tmp_path / "marketaux/latest_marketaux_provider_status.html",
        "DIAGNOSTICS_JSON": tmp_path / "marketaux/latest_marketaux_diagnostics.json",
        "DIAGNOSTICS_HTML": tmp_path / "marketaux/latest_marketaux_diagnostics.html",
    }.items():
        monkeypatch.setattr(f"projects.alphahunter.nightly.news_catalysts.marketaux_news_provider.{name}", value)
    monkeypatch.setattr(
        "projects.alphahunter.nightly.news_catalysts.marketaux_news_provider.urllib.request.urlopen",
        lambda url, timeout: FakeHTTPResponse(_marketaux_payload()),
    )
    provider = MarketauxNewsProvider({})
    events, diag = provider.fetch("AAPL", limit=3)
    assert diag["provider_status"] == "succeeded"
    assert events[0].headline == "Apple announces buyback"
    assert (tmp_path / "marketaux/latest_marketaux_provider_status.html").exists()
    assert "market-key" not in (tmp_path / "marketaux/latest_marketaux_news_raw.json").read_text()


def test_mocked_marketaux_empty_data_becomes_no_results(monkeypatch):
    monkeypatch.setattr("projects.alphahunter.nightly.news_catalysts.marketaux_news_provider.get_env", lambda name: "key" if name == "QAVOREL_MARKETAUX_API_KEY" else None)
    monkeypatch.setattr(
        "projects.alphahunter.nightly.news_catalysts.marketaux_news_provider.urllib.request.urlopen",
        lambda url, timeout: FakeHTTPResponse({"data": []}),
    )
    provider = MarketauxNewsProvider({})
    events, diag = provider.fetch("AAPL")
    assert events == []
    assert diag["provider_status"] == "no_results"


@pytest.mark.parametrize(
    ("status_code", "expected"),
    [
        (402, "usage_limit_reached"),
        (429, "rate_limited"),
        (401, "unauthorized"),
        (403, "restricted"),
    ],
)
def test_marketaux_http_statuses_are_classified(monkeypatch, status_code, expected):
    monkeypatch.setattr("projects.alphahunter.nightly.news_catalysts.marketaux_news_provider.get_env", lambda name: "key" if name == "QAVOREL_MARKETAUX_API_KEY" else None)

    def fail(url, timeout):
        raise HTTPError(url, status_code, expected, {}, None)

    monkeypatch.setattr("projects.alphahunter.nightly.news_catalysts.marketaux_news_provider.urllib.request.urlopen", fail)
    provider = MarketauxNewsProvider({})
    events, diag = provider.fetch("AAPL")
    assert events == []
    assert diag["provider_status"] == expected


def test_mocked_finnhub_empty_list_becomes_no_results(monkeypatch):
    monkeypatch.setattr("projects.alphahunter.nightly.news_catalysts.finnhub_company_news_provider.get_env", lambda name: "key" if name == "QAVOREL_FINNHUB_API_KEY" else None)
    monkeypatch.setattr(
        "projects.alphahunter.nightly.news_catalysts.finnhub_company_news_provider.urllib.request.urlopen",
        lambda url, timeout: FakeHTTPResponse([]),
    )
    provider = FinnhubCompanyNewsProvider({})
    events, diag = provider.fetch("AAPL")
    assert events == []
    assert diag["provider_status"] == "no_results"


def test_finnhub_http_429_becomes_rate_limited(monkeypatch):
    monkeypatch.setattr("projects.alphahunter.nightly.news_catalysts.finnhub_company_news_provider.get_env", lambda name: "key" if name == "QAVOREL_FINNHUB_API_KEY" else None)

    def fail(url, timeout):
        raise HTTPError(url, 429, "Too Many Requests", {}, None)

    monkeypatch.setattr("projects.alphahunter.nightly.news_catalysts.finnhub_company_news_provider.urllib.request.urlopen", fail)
    provider = FinnhubCompanyNewsProvider({})
    events, diag = provider.fetch("AAPL")
    assert events == []
    assert diag["provider_status"] == "rate_limited"


@pytest.mark.parametrize("status", [401, 403])
def test_finnhub_auth_errors_become_unauthorized(monkeypatch, status):
    monkeypatch.setattr("projects.alphahunter.nightly.news_catalysts.finnhub_company_news_provider.get_env", lambda name: "key" if name == "QAVOREL_FINNHUB_API_KEY" else None)

    def fail(url, timeout):
        raise HTTPError(url, status, "Unauthorized", {}, None)

    monkeypatch.setattr("projects.alphahunter.nightly.news_catalysts.finnhub_company_news_provider.urllib.request.urlopen", fail)
    provider = FinnhubCompanyNewsProvider({})
    events, diag = provider.fetch("AAPL")
    assert events == []
    assert diag["provider_status"] == "unauthorized"


def test_finnhub_timeout_status(monkeypatch):
    monkeypatch.setattr("projects.alphahunter.nightly.news_catalysts.finnhub_company_news_provider.get_env", lambda name: "key" if name == "QAVOREL_FINNHUB_API_KEY" else None)

    def fail(url, timeout):
        raise URLError("timed out")

    monkeypatch.setattr("projects.alphahunter.nightly.news_catalysts.finnhub_company_news_provider.urllib.request.urlopen", fail)
    provider = FinnhubCompanyNewsProvider({})
    events, diag = provider.fetch("AAPL")
    assert events == []
    assert diag["provider_status"] == "timeout"


def test_alpha_vantage_news_provider_parses_mocked_response():
    payload = {
        "feed": [
            {
                "title": "Apple gets analyst upgrade",
                "summary": "Price target raised",
                "source": "ExampleWire",
                "url": "https://example.test/aapl",
                "time_published": "20260603T120000",
                "ticker_sentiment": [{"ticker": "AAPL", "ticker_sentiment_label": "Bullish"}],
            }
        ]
    }
    events = normalize_alpha_vantage_news(payload, "AAPL")
    assert len(events) == 1
    assert events[0].provider == "alpha_vantage"
    assert events[0].sentiment_label == "positive"


def test_news_classifier_detects_dilution_and_guidance_raise():
    dilution = classify_text("Company announces secondary offering and dilution")
    assert dilution.sentiment_label == "negative"
    assert dilution.severity == "severe"
    raised = classify_text("Company earnings beat and raises guidance")
    assert raised.sentiment_label == "positive"


def test_severe_negative_blocks_sandbox():
    event = NewsCatalystEvent(
        ticker="XYZ",
        headline="XYZ announces secondary offering",
        published_at="2026-06-03T12:00:00Z",
        provider="fmp",
    )
    summary = summarize_ticker_news("XYZ", [event], config=NewsCatalystConfig())
    assert summary.news_gate_status == "blocked"
    assert summary.catalyst_action == "block_sandbox"


def test_news_unavailable_blocks_sandbox_by_default():
    summary = summarize_ticker_news("XYZ", [], config=NewsCatalystConfig())
    assert summary.latest_news_checked is False
    assert summary.news_gate_status == "unavailable"
    assert summary.catalyst_action == "block_sandbox"


def test_no_results_sets_latest_news_checked_true_and_allows_sandbox():
    summary = summarize_ticker_news(
        "AAPL",
        [],
        config=NewsCatalystConfig(),
        routing={"provider_status": "no_results", "provider_selected": "finnhub", "live_news_verified": True},
    )
    assert summary.latest_news_checked is True
    assert summary.live_news_verified is True
    assert summary.provider_status == "no_results"
    assert summary.news_gate_status == "passed"
    assert summary.catalyst_action == "allow_sandbox"
    assert "no recent company news" in summary.news_gate_reason.lower()


def test_no_results_is_not_provider_failure():
    summary = summarize_ticker_news(
        "AAPL",
        [],
        config=NewsCatalystConfig(),
        routing={"provider_status": "no_results", "provider_selected": "finnhub", "live_news_verified": True},
    )
    assert summary.news_gate_status != "unavailable"
    assert "failed" not in summary.news_gate_reason.lower()


def test_positive_catalyst_allows_sandbox_if_other_gates_pass():
    event = NewsCatalystEvent(
        ticker="XYZ",
        headline="XYZ earnings beat and guidance raised",
        published_at=__import__("datetime").datetime.now(__import__("datetime").timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        provider="fmp",
    )
    summary = summarize_ticker_news("XYZ", [event], config=NewsCatalystConfig())
    row = {"ticker": "XYZ"}
    apply_summary_to_candidate(row, summary)
    assert row["latest_news_checked"] is True
    assert row["sandbox_news_gate_passed"] is True
    assert row["news_gate_status"] == "passed"


class FakeProvider:
    available = True

    def __init__(self, status, events=None):
        self.status = status
        self.events = events or []
        self.fetch_count = 0

    def fetch(self, ticker, **kwargs):
        self.fetch_count += 1
        return self.events, {"provider": "fake", "ticker": ticker, "provider_status": self.status, "success": self.status in {"succeeded", "no_results"}, "event_count": len(self.events)}


def test_fmp_restricted_response_triggers_fallback(monkeypatch):
    event = NewsCatalystEvent(
        ticker="AAPL",
        headline="Apple announces buyback",
        published_at="2026-06-03T12:00:00Z",
        provider="finnhub",
    )
    monkeypatch.setattr(
        router_module,
        "_providers",
        lambda config, provider_config: {
            "fmp": FakeProvider("restricted"),
            "finnhub": FakeProvider("succeeded", [event]),
        },
    )
    monkeypatch.setattr(router_module, "load_cached_events", lambda *args, **kwargs: ([], "missing", None))
    result = router_module.fetch_news_for_tickers(
        ["AAPL"],
        config=NewsCatalystConfig(provider_order=["fmp", "finnhub"], provider_mode="live"),
        provider_config={},
    )
    routing = result["routing"]["AAPL"]
    assert [item["provider_status"] for item in routing["providers_attempted"]] == ["restricted", "succeeded"]
    assert routing["provider_status"] == "succeeded"
    assert result["events_by_ticker"]["AAPL"][0].headline == "Apple announces buyback"


def test_fmp_restricted_is_not_treated_as_no_results(monkeypatch):
    monkeypatch.setattr(router_module, "_providers", lambda config, provider_config: {"fmp": FakeProvider("restricted")})
    monkeypatch.setattr(router_module, "load_cached_events", lambda *args, **kwargs: ([], "missing", None))
    result = router_module.fetch_news_for_tickers(["AAPL"], config=NewsCatalystConfig(provider_order=["fmp"], provider_mode="live"), provider_config={})
    assert result["routing"]["AAPL"]["provider_status"] == "restricted"
    assert result["routing"]["AAPL"]["providers_attempted"][0]["provider_status"] == "restricted"


def test_router_uses_marketaux_before_finnhub_in_auto_mode(monkeypatch, tmp_path):
    event = NewsCatalystEvent(
        ticker="AAPL",
        headline="Apple announces buyback",
        published_at="2026-06-03T12:00:00Z",
        provider="marketaux",
    )
    monkeypatch.setattr(
        router_module,
        "_providers",
        lambda config, provider_config: {
            "marketaux": FakeProvider("succeeded", [event]),
            "finnhub": FakeProvider("succeeded", [NewsCatalystEvent(ticker="AAPL", headline="Finnhub fallback", provider="finnhub")]),
        },
    )
    monkeypatch.setattr(router_module, "load_cached_events", lambda *args, **kwargs: ([], "missing", None))
    monkeypatch.setattr(router_module, "write_cached_events", lambda *args, **kwargs: tmp_path / "cache.json")
    result = router_module.fetch_news_for_tickers(
        ["AAPL"],
        config=NewsCatalystConfig(
            provider="auto",
            provider_mode="live",
            provider_order=["marketaux", "finnhub"],
            marketaux_run_capability_probe_once_per_day=False,
            marketaux_skip_provider_if_capability_restricted=False,
        ),
        provider_config={},
    )
    routing = result["routing"]["AAPL"]
    assert routing["provider_selected"] == "marketaux"
    assert [item["provider_status"] for item in routing["providers_attempted"]] == ["succeeded"]
    assert result["events_by_ticker"]["AAPL"][0].provider == "marketaux"


def test_router_falls_back_to_finnhub_when_marketaux_rate_limited(monkeypatch, tmp_path):
    event = NewsCatalystEvent(
        ticker="AAPL",
        headline="Apple announces buyback",
        published_at="2026-06-03T12:00:00Z",
        provider="finnhub",
    )
    monkeypatch.setattr(
        router_module,
        "_providers",
        lambda config, provider_config: {
            "marketaux": FakeProvider("rate_limited"),
            "finnhub": FakeProvider("succeeded", [event]),
        },
    )
    monkeypatch.setattr(router_module, "load_cached_events", lambda *args, **kwargs: ([], "missing", None))
    monkeypatch.setattr(router_module, "write_cached_events", lambda *args, **kwargs: tmp_path / "cache.json")
    result = router_module.fetch_news_for_tickers(
        ["AAPL"],
        config=NewsCatalystConfig(
            provider="auto",
            provider_mode="live",
            provider_order=["marketaux", "finnhub"],
            marketaux_run_capability_probe_once_per_day=False,
            marketaux_skip_provider_if_capability_restricted=False,
        ),
        provider_config={},
    )
    routing = result["routing"]["AAPL"]
    assert [item["provider_status"] for item in routing["providers_attempted"]] == ["rate_limited", "succeeded"]
    assert routing["provider_selected"] == "finnhub"
    assert routing["provider_status"] == "succeeded"


def test_router_skips_marketaux_when_capability_says_restricted(monkeypatch, tmp_path):
    event = NewsCatalystEvent(
        ticker="AAPL",
        headline="Apple announces buyback",
        published_at="2026-06-03T12:00:00Z",
        provider="finnhub",
    )
    monkeypatch.setattr(
        router_module,
        "_providers",
        lambda config, provider_config: {
            "marketaux": FakeProvider("succeeded", [NewsCatalystEvent(ticker="AAPL", headline="Marketaux should not run", provider="marketaux")]),
            "finnhub": FakeProvider("succeeded", [event]),
        },
    )
    monkeypatch.setattr(
        router_module,
        "load_marketaux_capabilities",
        lambda: {
            "provider": "marketaux",
            "generic_news_available": True,
            "symbol_news_available": False,
            "symbol_probe_status": "endpoint_access_restricted",
            "recommended_mode": "generic_only",
        },
    )
    monkeypatch.setattr(router_module, "load_cached_events", lambda *args, **kwargs: ([], "missing", None))
    monkeypatch.setattr(router_module, "write_cached_events", lambda *args, **kwargs: tmp_path / "cache.json")
    result = router_module.fetch_news_for_tickers(
        ["AAPL"],
        config=NewsCatalystConfig(provider="auto", provider_mode="live", provider_order=["marketaux", "finnhub"]),
        provider_config={},
    )
    routing = result["routing"]["AAPL"]
    assert routing["providers_attempted"][0]["provider_status"] == "restricted"
    assert routing["providers_attempted"][0]["capability_status"] == "endpoint_access_restricted"
    assert routing["provider_selected"] == "finnhub"


def _fallback_only_capabilities():
    return {
        "provider": "marketaux",
        "generic_news_available": False,
        "symbol_news_available": False,
        "generic_probe_status": "endpoint_access_restricted",
        "symbol_probe_status": "endpoint_access_restricted",
        "last_probe_status": "endpoint_access_restricted",
        "recommended_mode": "fallback_only",
    }


def test_marketaux_fallback_only_skips_runtime_calls(monkeypatch):
    marketaux = FakeProvider("succeeded", [NewsCatalystEvent(ticker="AAPL", headline="Marketaux should not run", provider="marketaux")])
    finnhub = FakeProvider("not_configured")
    monkeypatch.setattr(router_module, "_providers", lambda config, provider_config: {"marketaux": marketaux, "finnhub": finnhub})
    monkeypatch.setattr(router_module, "load_marketaux_capabilities", _fallback_only_capabilities)
    monkeypatch.setattr(router_module, "load_cached_events", lambda *args, **kwargs: ([], "missing", None))
    result = router_module.fetch_news_for_tickers(
        ["AAPL"],
        config=NewsCatalystConfig(
            provider="auto",
            provider_mode="live",
            provider_order=["marketaux", "finnhub"],
            marketaux_run_capability_probe_once_per_day=False,
        ),
        provider_config={},
    )
    attempt = result["routing"]["AAPL"]["providers_attempted"][0]
    assert attempt["provider_status"] == "marketaux_skipped_due_to_restricted_capability"
    assert attempt["runtime_calls_skipped"] is True
    assert marketaux.fetch_count == 0


def test_router_uses_finnhub_when_marketaux_fallback_only(monkeypatch, tmp_path):
    event = NewsCatalystEvent(ticker="AAPL", headline="Apple announces buyback", published_at="2026-06-03T12:00:00Z", provider="finnhub")
    marketaux = FakeProvider("succeeded", [NewsCatalystEvent(ticker="AAPL", headline="Marketaux should not run", provider="marketaux")])
    finnhub = FakeProvider("succeeded", [event])
    monkeypatch.setattr(router_module, "_providers", lambda config, provider_config: {"marketaux": marketaux, "finnhub": finnhub})
    monkeypatch.setattr(router_module, "load_marketaux_capabilities", _fallback_only_capabilities)
    monkeypatch.setattr(router_module, "load_cached_events", lambda *args, **kwargs: ([], "missing", None))
    monkeypatch.setattr(router_module, "write_cached_events", lambda *args, **kwargs: tmp_path / "cache.json")
    result = router_module.fetch_news_for_tickers(
        ["AAPL"],
        config=NewsCatalystConfig(
            provider="auto",
            provider_mode="live",
            provider_order=["marketaux", "finnhub"],
            marketaux_run_capability_probe_once_per_day=False,
        ),
        provider_config={},
    )
    routing = result["routing"]["AAPL"]
    assert [item["provider_status"] for item in routing["providers_attempted"]] == ["marketaux_skipped_due_to_restricted_capability", "succeeded"]
    assert routing["provider_selected"] == "finnhub"
    assert routing["provider_status"] == "succeeded"
    assert marketaux.fetch_count == 0
    assert finnhub.fetch_count == 1


def test_router_uses_fresh_local_cache_when_marketaux_fallback_only_and_finnhub_unavailable(monkeypatch):
    event = NewsCatalystEvent(ticker="AAPL", headline="Fresh cached headline", published_at="2026-06-03T12:00:00Z", provider="local_cache")
    marketaux = FakeProvider("succeeded", [NewsCatalystEvent(ticker="AAPL", headline="Marketaux should not run", provider="marketaux")])
    monkeypatch.setattr(router_module, "_providers", lambda config, provider_config: {"marketaux": marketaux})
    monkeypatch.setattr(router_module, "load_marketaux_capabilities", _fallback_only_capabilities)

    def fake_cache(ticker, provider, *args, **kwargs):
        if provider == "local_cache":
            return [event], "fresh", Path("/tmp/news-cache.json")
        return [], "missing", None

    monkeypatch.setattr(router_module, "load_cached_events", fake_cache)
    result = router_module.fetch_news_for_tickers(
        ["AAPL"],
        config=NewsCatalystConfig(
            provider="auto",
            provider_mode="live",
            provider_order=["marketaux", "finnhub", "local_cache"],
            marketaux_run_capability_probe_once_per_day=False,
        ),
        provider_config={},
    )
    routing = result["routing"]["AAPL"]
    assert routing["provider_selected"] == "local_cache"
    assert routing["provider_status"] == "cache_fresh"
    assert marketaux.fetch_count == 0


def test_sandbox_blocked_when_marketaux_fallback_only_and_no_fallback(monkeypatch):
    marketaux = FakeProvider("succeeded", [NewsCatalystEvent(ticker="AAPL", headline="Marketaux should not run", provider="marketaux")])
    monkeypatch.setattr(router_module, "_providers", lambda config, provider_config: {"marketaux": marketaux})
    monkeypatch.setattr(router_module, "load_marketaux_capabilities", _fallback_only_capabilities)
    monkeypatch.setattr(router_module, "load_cached_events", lambda *args, **kwargs: ([], "missing", None))
    result = news_gate_module.build_news_gate(
        ["AAPL"],
        config=NewsCatalystConfig(
            provider="auto",
            provider_mode="live",
            provider_order=["marketaux", "finnhub", "local_cache"],
            marketaux_run_capability_probe_once_per_day=False,
        ),
        provider_config={},
    )
    summary = result["summaries"]["AAPL"]
    assert summary.provider_status == "marketaux_skipped_due_to_restricted_capability"
    assert summary.news_gate_status == "unavailable"
    assert summary.catalyst_action == "block_sandbox"
    assert "Marketaux restricted" in summary.news_gate_reason
    assert marketaux.fetch_count == 0


def test_force_marketaux_news_call_performs_call_but_keeps_restricted_status(monkeypatch):
    marketaux = FakeProvider("restricted")
    monkeypatch.setattr(router_module, "_providers", lambda config, provider_config: {"marketaux": marketaux})
    monkeypatch.setattr(router_module, "load_marketaux_capabilities", _fallback_only_capabilities)
    monkeypatch.setattr(router_module, "load_cached_events", lambda *args, **kwargs: ([], "missing", None))
    result = router_module.fetch_news_for_tickers(
        ["AAPL"],
        config=NewsCatalystConfig(
            provider="marketaux",
            provider_mode="live",
            force_marketaux_news_call=True,
            marketaux_run_capability_probe_once_per_day=False,
        ),
        provider_config={},
    )
    routing = result["routing"]["AAPL"]
    assert routing["providers_attempted"][0]["provider_status"] == "restricted"
    assert routing["provider_status"] == "restricted"
    assert marketaux.fetch_count == 1


def test_marketaux_restricted_without_fallback_blocks_sandbox(monkeypatch):
    monkeypatch.setattr(
        router_module,
        "_providers",
        lambda config, provider_config: {"marketaux": FakeProvider("restricted")},
    )
    monkeypatch.setattr(router_module, "load_marketaux_capabilities", lambda: {})
    monkeypatch.setattr(router_module, "load_cached_events", lambda *args, **kwargs: ([], "missing", None))
    result = news_gate_module.build_news_gate(
        ["AAPL"],
        config=NewsCatalystConfig(provider="marketaux", provider_mode="live"),
        provider_config={},
    )
    summary = result["summaries"]["AAPL"]
    assert summary.provider_status == "restricted"
    assert summary.news_gate_status == "unavailable"
    assert summary.catalyst_action == "block_sandbox"


def test_no_configured_provider_creates_news_unavailable_status(monkeypatch):
    monkeypatch.setattr(router_module, "_providers", lambda config, provider_config: {})
    monkeypatch.setattr(router_module, "load_cached_events", lambda *args, **kwargs: ([], "missing", None))
    result = news_gate_module.build_news_gate(["AAPL"], config=NewsCatalystConfig(provider_order=["finnhub"], provider_mode="live"), provider_config={})
    summary = result["summaries"]["AAPL"]
    assert summary.news_gate_status == "unavailable"
    assert summary.latest_news_checked is False


def test_fresh_local_cache_counts_as_checked(monkeypatch):
    event = NewsCatalystEvent(ticker="AAPL", headline="Apple announces buyback", published_at="2026-06-03T12:00:00Z", provider="local_cache")

    def fake_cache(*args, **kwargs):
        return [event], "fresh", Path("/tmp/cache.json")

    monkeypatch.setattr(router_module, "load_cached_events", fake_cache)
    result = news_gate_module.build_news_gate(["AAPL"], config=NewsCatalystConfig(provider="local-cache", provider_mode="local-outputs-only"), provider_config={})
    summary = result["summaries"]["AAPL"]
    assert summary.latest_news_checked is True
    assert summary.provider_status == "cache_fresh"


def test_fresh_empty_cache_counts_as_checked(monkeypatch):
    def fake_cache(*args, **kwargs):
        return [], "fresh_empty", Path("/tmp/cache.json")

    monkeypatch.setattr(router_module, "load_cached_events", fake_cache)
    result = news_gate_module.build_news_gate(["AAPL"], config=NewsCatalystConfig(provider="finnhub", provider_mode="live"), provider_config={})
    summary = result["summaries"]["AAPL"]
    assert summary.latest_news_checked is True
    assert summary.provider_status == "cache_fresh"
    assert summary.news_gate_status == "passed"


def test_stale_local_cache_counts_as_stale(monkeypatch):
    event = NewsCatalystEvent(ticker="AAPL", headline="Apple announces buyback", published_at="2026-05-25T12:00:00Z", provider="local_cache")

    def fake_cache(*args, **kwargs):
        return [event], "stale", Path("/tmp/cache.json")

    monkeypatch.setattr(router_module, "load_cached_events", fake_cache)
    result = news_gate_module.build_news_gate(["AAPL"], config=NewsCatalystConfig(provider="local-cache", provider_mode="local-outputs-only"), provider_config={})
    summary = result["summaries"]["AAPL"]
    assert summary.latest_news_checked is False
    assert summary.news_gate_status == "stale"
    assert summary.news_source_mode == "local_cache_no_call"
    assert summary.live_news_verified is False


def test_positive_catalyst_increases_catalyst_score():
    positive = summarize_ticker_news(
        "AAPL",
        [NewsCatalystEvent(ticker="AAPL", headline="Apple earnings beat and raises guidance", published_at="2026-06-03T12:00:00Z", provider="finnhub")],
        config=NewsCatalystConfig(),
        routing={"provider_status": "succeeded", "provider_selected": "finnhub", "live_news_verified": True},
    )
    unavailable = summarize_ticker_news("MSFT", [], config=NewsCatalystConfig(), routing={"provider_status": "unavailable"})
    assert positive.catalyst_score > unavailable.catalyst_score


def test_news_aware_reranking_changes_rank_order(monkeypatch):
    payload = {
        "mode": "sp500_nightly",
        "picks": {
            "mode": "sp500_top5",
            "top_n_requested": 2,
            "top5": [
                {"ticker": "AAA", "top5_score": 80, "rank": 2, "readiness_badge": "Ready Now"},
                {"ticker": "BBB", "top5_score": 95, "rank": 1, "readiness_badge": "Ready Now"},
            ],
            "ranked_candidates": [
                {"ticker": "AAA", "top5_score": 80, "rank": 2, "readiness_badge": "Ready Now"},
                {"ticker": "BBB", "top5_score": 95, "rank": 1, "readiness_badge": "Ready Now"},
            ],
            "summary": {"top_n_requested": 2},
        },
    }

    def fake_fetch(tickers, *, config, provider_config=None):
        return {
            "events_by_ticker": {
                "AAA": [NewsCatalystEvent(ticker="AAA", headline="AAA earnings beat and raises guidance", published_at="2026-06-03T12:00:00Z", provider="finnhub")]
            },
            "routing": {
                "AAA": {"provider_status": "succeeded", "provider_selected": "finnhub", "providers_attempted": [], "live_news_verified": True, "news_source_mode": "live_provider"},
                "BBB": {"provider_status": "unavailable", "provider_selected": "", "providers_attempted": [], "live_news_verified": False, "news_source_mode": "provider_unavailable"},
            },
            "diagnostics": [],
            "news_provider_calls_made": 1,
        }

    monkeypatch.setattr(news_gate_module, "fetch_news_for_tickers", fake_fetch)
    result = apply_news_gate_to_sp500_payload(payload, config=NewsCatalystConfig(), provider_config={})
    assert payload["picks"]["top5"][0]["ticker"] == "AAA"
    assert result["rerank"][0]["ticker"] == "AAA"
    assert "news_rerank_html" in result["output_paths"]
