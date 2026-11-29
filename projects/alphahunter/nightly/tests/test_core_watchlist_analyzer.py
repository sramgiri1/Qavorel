from pathlib import Path

from projects.alphahunter.nightly.core_watchlist.core_watchlist_analyzer import apply_core_watchlist_universe
from core_watchlist_test_helpers import make_core_config


def test_core_watchlist_analyzer_uses_core_universe_file(tmp_path):
    fixture = make_core_config(tmp_path)
    config, universe_path = apply_core_watchlist_universe(
        {
            "universe_file": "broad.csv",
            "max_market_cap": 50_000_000_000,
            "min_market_cap": 300_000_000,
            "min_avg_dollar_volume_30d": 5_000_000,
            "max_tickers_per_run": 10,
        },
        str(fixture["config_path"]),
        rebuild=True,
        target_count=50,
    )
    assert config["_core_watchlist_enabled"] is True
    assert config["universe_file"] == universe_path
    assert config["max_market_cap"] >= 10_000_000_000_000
    assert config["min_market_cap"] >= 10_000_000_000
    assert config["min_avg_dollar_volume_30d"] >= 50_000_000
    assert config["max_tickers_per_run"] >= 50
    assert Path(universe_path).exists()
