from projects.alphahunter.broker.etrade.etrade_types import ETradeResponse
from projects.alphahunter.providers.etrade_market_data_provider import (
    ETradeMarketDataProvider,
    normalize_etrade_quote_payload,
    quote_snapshot_rows_for_yahoo_style,
)


def _mock_quote(symbol="AAPL", *, status="REALTIME", price=200.0):
    return {
        "QuoteResponse": {
            "QuoteData": [
                {
                    "dateTimeUTC": "2026-06-03T14:30:00Z",
                    "quoteStatus": status,
                    "Product": {"symbol": symbol, "securityType": "EQ"},
                    "All": {
                        "companyName": f"{symbol} Inc.",
                        "lastTrade": price,
                        "bid": price - 0.05,
                        "ask": price + 0.05,
                        "previousClose": price - 2,
                        "open": price - 1,
                        "high": price + 3,
                        "low": price - 4,
                        "totalVolume": 1000000,
                        "averageVolume": 900000,
                        "week52High": price + 20,
                        "week52Low": price - 40,
                        "eps": 6.5,
                        "peRatio": 30,
                        "marketCap": 3000000000,
                        "nextEarningDate": "2026-07-20",
                    },
                }
            ]
        }
    }


class FakeQuoteClient:
    def __init__(self):
        self.calls = []

    def request(self, method, path, **kwargs):
        self.calls.append((method, path, kwargs))
        symbol = path.split("/quote/")[-1].split(".json")[0].split(",")[0]
        return ETradeResponse(status_code=200, data=_mock_quote(symbol=symbol))


def test_etrade_quote_provider_parses_mocked_quote_response():
    snapshots = normalize_etrade_quote_payload(_mock_quote(), environment="production", detail_flag="ALL", fetched_at="2026-06-03T14:30:00Z")
    assert len(snapshots) == 1
    item = snapshots[0]
    assert item.ticker == "AAPL"
    assert item.last_price == 200.0
    assert item.bid == 199.95
    assert item.ask == 200.05
    assert item.spread_bps == 5.0
    assert item.realtime_status == "realtime"
    assert item.next_earning_date == "2026-07-20"


def test_sandbox_quote_is_marked_sandbox_sample():
    snapshots = normalize_etrade_quote_payload(_mock_quote(), environment="sandbox", detail_flag="ALL")
    assert snapshots[0].realtime_status == "sandbox_sample"
    assert snapshots[0].quote_freshness_status == "sandbox_sample"


def test_batch_quote_splits_into_chunks_and_passes_detail_flags(monkeypatch, tmp_path):
    import projects.alphahunter.providers.etrade_market_data_provider as mod

    monkeypatch.setattr(mod, "QUOTE_CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(mod, "PROVIDER_LOG_DIR", tmp_path / "logs")
    monkeypatch.setattr(mod, "LATEST_QUOTES_JSON", tmp_path / "cache/latest_etrade_quotes.json")
    monkeypatch.setattr(mod, "LATEST_QUOTES_HTML", tmp_path / "cache/latest_etrade_quotes.html")
    monkeypatch.setattr(mod, "USAGE_JSON", tmp_path / "logs/usage.json")
    monkeypatch.setattr(mod, "USAGE_HTML", tmp_path / "logs/usage.html")
    monkeypatch.setattr(mod, "ROUTING_JSON", tmp_path / "logs/routing.json")
    monkeypatch.setattr(mod, "ROUTING_HTML", tmp_path / "logs/routing.html")
    monkeypatch.setattr(ETradeMarketDataProvider, "preflight", lambda self, renew_if_stale=False: {"available": True, "warnings": [], "errors": []})
    client = FakeQuoteClient()
    provider = ETradeMarketDataProvider({"etrade_market_data": {"environment": "production", "batch_size": 2, "max_quote_calls_per_run": 3}}, client=client)
    payload = provider.fetch_quotes(["AAPL", "MSFT", "NVDA"], provider_mode="live", detail_flag="ALL", require_earnings_date=True)
    assert len(client.calls) == 2
    assert client.calls[0][2]["params"]["detailFlag"] == "ALL"
    assert client.calls[0][2]["params"]["requireEarningsDate"] == "true"
    assert payload["usage"]["etrade_quote_calls_attempted"] == 2


def test_etrade_computed_gainer_rows_include_percent_change():
    snapshots = normalize_etrade_quote_payload(_mock_quote(price=110), environment="production", detail_flag="ALL")
    rows = quote_snapshot_rows_for_yahoo_style(snapshots)
    assert rows[0]["symbol"] == "AAPL"
    assert rows[0]["regularMarketChangePercent"] > 0
    assert rows[0]["quote_provider"] == "etrade"

