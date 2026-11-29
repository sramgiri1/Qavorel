from __future__ import annotations

from projects.alphahunter.analysis.ticker.ticker_news_level_extractor import extract_external_levels


def test_external_ibd_levels_are_extracted():
    levels = extract_external_levels(
        {
            "headlines": [
                {
                    "headline": "IBD says AXGN has a trendline entry at $42.83 and double-bottom buy point at $44.22",
                    "source": "Investor's Business Daily",
                    "published_at": "2026-06-06T12:00:00Z",
                }
            ]
        }
    )
    by_type = {item["level_type"]: item for item in levels}
    assert by_type["trendline_entry"]["price"] == 42.83
    assert by_type["double_bottom_buy_point"]["price"] == 44.22
    assert by_type["trendline_entry"]["used_in_setup"] is False
