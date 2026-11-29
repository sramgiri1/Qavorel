from projects.alphahunter.nightly.core_watchlist.core_watchlist_config import load_core_watchlist_config


def test_core_watchlist_config_loads():
    config = load_core_watchlist_config()
    assert config["watchlist_name"] == "Core 50 S&P 500 Liquidity Watchlist"
    assert config["provider_calls_allowed"] is False
