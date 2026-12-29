import io
import json

from projects.alphahunter.nightly.core_watchlist.sp500_constituents import (
    build_sp500_refresh_url,
    load_bundled_sp500_constituents,
    load_sp500_constituents,
    refresh_sp500_constituents,
)
from core_watchlist_test_helpers import make_core_config


def test_bundled_sp500_fallback_is_complete_when_cache_missing(tmp_path):
    config = {
        "input_files": {"cached_sp500_constituents_json": str(tmp_path / "missing_sp500_constituents_cache.json")},
    }
    rows, meta = load_sp500_constituents(config)
    bundled, bundled_meta = load_bundled_sp500_constituents()
    tickers = {row.ticker for row in rows}
    assert meta["source"] == "bundled_static"
    assert bundled_meta["source"] == "bundled_static"
    assert len(rows) >= 490
    assert len(rows) == len(bundled)
    assert {"AAPL", "MSFT", "LNG", "ROIV", "RKT", "BRK-B"} <= tickers
    assert "ARE" not in tickers
    assert bundled_meta.get("as_of")
    assert bundled_meta.get("source_url")
    sectors = {row.sector for row in rows}
    assert "Information Technology" in sectors
    assert "Health Care" in sectors


def test_sp500_constituent_cache_loads(tmp_path):
    fixture = make_core_config(tmp_path)
    rows, meta = load_sp500_constituents(fixture["config"])
    assert rows[0].ticker == "AAA"
    assert meta["source"] == "local_cache"


def test_sp500_refresh_builds_stable_endpoint_url(tmp_path, monkeypatch):
    fixture = make_core_config(tmp_path)
    monkeypatch.setenv("ALPHAHUNTER_FMP_API_KEY", "secret")
    url = build_sp500_refresh_url(fixture["config"], redacted=True)
    assert "https://financialmodelingprep.com/stable/sp500-constituent" in url
    assert "apikey=%5BREDACTED%5D" in url


def test_refresh_uses_one_mocked_fmp_call(tmp_path, monkeypatch):
    fixture = make_core_config(tmp_path)
    calls = []

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps([{"symbol": "AAA", "name": "AAA Corp", "sector": "Information Technology"}]).encode()

    def fake_urlopen(url, timeout=0):
        calls.append(url)
        return Response()

    monkeypatch.setenv("ALPHAHUNTER_FMP_API_KEY", "secret")
    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    result = refresh_sp500_constituents(fixture["config"], max_fmp_calls=1)
    assert len(calls) == 1
    assert result["fmp_calls_made"] == 1
    assert result["fmp_requests_succeeded"] == 1
