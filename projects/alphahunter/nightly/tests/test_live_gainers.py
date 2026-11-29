from projects.alphahunter.nightly.live_gainers.live_gainers_config import parse_seed_tickers
from projects.alphahunter.nightly.live_gainers.live_gainers_integration import run_live_gainers
from projects.alphahunter.nightly.sp500_movers.sp500_movers_engine import build_sp500_movers


def _row(ticker, pct, *, price=20.0, previous=16.0, volume=2_000_000, avg=500_000):
    return {
        "symbol": ticker,
        "shortName": f"{ticker} Corp",
        "regularMarketPrice": price,
        "regularMarketPreviousClose": previous,
        "regularMarketChangePercent": pct,
        "regularMarketVolume": volume,
        "averageVolume": avg,
        "regularMarketDayHigh": price + 1,
        "regularMarketDayLow": price - 1,
        "regularMarketOpen": previous + 0.5,
    }


def test_manual_seed_ticker_list_parses():
    assert parse_seed_tickers("HPE, MRVL;LEGN,,GNRC,DG") == ["HPE", "MRVL", "LEGN", "GNRC", "DG"]


def test_seeded_live_gainers_are_analyzed_and_sp500_marked(monkeypatch):
    market_rows = [
        _row("HPE", 25.04, price=25, previous=20),
        _row("MRVL", 22.32, price=88, previous=72),
        _row("LEGN", 19.44, price=44, previous=37),
        _row("GNRC", 9.0, price=180, previous=165),
        _row("DG", 5.0, price=105, previous=100),
    ]
    monkeypatch.setattr("projects.alphahunter.nightly.live_gainers.live_gainers_integration.fetch_yfinance_day_gainers", lambda count: (market_rows, []))
    monkeypatch.setattr("projects.alphahunter.nightly.live_gainers.live_gainers_integration.fetch_yfinance_seed_quotes", lambda tickers: ([], []))

    payload = run_live_gainers(provider_mode="live", seed_tickers="HPE,MRVL,LEGN,GNRC,DG", max_live_gainer_provider_calls=25)

    sp500 = {item["ticker"] for item in payload["sp500_gainers"]}
    market = {item["ticker"] for item in payload["market_gainers"]}
    assert {"HPE", "MRVL", "GNRC", "DG"}.issubset(sp500)
    assert "LEGN" not in sp500
    assert "LEGN" in market
    analysis = {item["ticker"]: item for item in payload["diagnostics"]["manual_seed_analysis"]}
    assert analysis["HPE"]["selected_as_mover"] is True
    assert analysis["LEGN"]["sp500_member"] is False


def test_top_movers_include_valid_seeded_sp500_gainers(monkeypatch):
    market_rows = [
        _row("HPE", 25.04, price=25, previous=20),
        _row("MRVL", 22.32, price=88, previous=72),
        _row("GNRC", 9.0, price=180, previous=165),
        _row("DG", 5.0, price=105, previous=100),
        _row("LEGN", 19.44, price=44, previous=37),
    ]
    monkeypatch.setattr("projects.alphahunter.nightly.live_gainers.live_gainers_integration.fetch_yfinance_day_gainers", lambda count: (market_rows, []))
    monkeypatch.setattr("projects.alphahunter.nightly.live_gainers.live_gainers_integration.fetch_yfinance_seed_quotes", lambda tickers: ([], []))
    run_live_gainers(provider_mode="live", seed_tickers="HPE,MRVL,LEGN,GNRC,DG", max_live_gainer_provider_calls=25)

    movers = build_sp500_movers({"core_watchlist_json": "missing.json", "include_live_gainers": True}, count=5)
    tickers = [item["ticker"] for item in movers["movers"]]

    assert "HPE" in tickers
    assert "MRVL" in tickers
    assert "LEGN" not in tickers
    assert movers["summary"]["live_gainers_considered"] >= 4


def test_duplicates_are_deduped_and_budget_is_recorded(monkeypatch):
    rows = [_row("HPE", 10.0, price=22, previous=20), _row("HPE", 25.0, price=25, previous=20)]
    monkeypatch.setattr("projects.alphahunter.nightly.live_gainers.live_gainers_integration.fetch_yfinance_day_gainers", lambda count: (rows, []))
    monkeypatch.setattr("projects.alphahunter.nightly.live_gainers.live_gainers_integration.fetch_yfinance_seed_quotes", lambda tickers: ([], []))

    payload = run_live_gainers(provider_mode="live", seed_tickers="HPE", max_live_gainer_provider_calls=1)

    hpe_rows = [item for item in payload["ranked_candidates"] if item["ticker"] == "HPE"]
    assert len(hpe_rows) == 1
    assert hpe_rows[0]["percent_change"] == 25.0
    assert payload["summary"]["provider_calls_made"] <= 1
