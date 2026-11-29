from __future__ import annotations

from projects.alphahunter.nightly.market_pulse.market_pulse_renderer import render_market_pulse_quality


def test_market_pulse_quality_requires_freshness(tmp_path) -> None:
    payload = {
        "spy_live": {"symbol": "SPY", "freshness_status": "fresh"},
        "index_snapshot": [{"symbol": "SPY", "freshness_status": "fresh"}],
        "market_movers": [{"ticker": "ABC", "freshness_status": "fresh"}],
        "market_losers": [{"ticker": "XYZ", "freshness_status": "fresh"}],
        "market_news": [{"headline": "Market", "freshness_status": "fresh"}],
        "sp500_news": [{"headline": "S&P", "freshness_status": "fresh"}],
        "sector_news": [{"sector": "Technology", "headline": "Sector", "freshness_status": "fresh"}],
    }
    quality = render_market_pulse_quality(payload, tmp_path / "quality.html")
    assert quality["status"] == "passed"
