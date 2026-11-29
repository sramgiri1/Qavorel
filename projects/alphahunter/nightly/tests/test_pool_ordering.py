from projects.alphahunter.nightly.selection.pool_ordering import order_pool, pool_order


def test_live_first_pool_order_puts_live_before_current_email():
    order = pool_order("sp500_movers", "live-first")
    assert order.index("live_gainers") < order.index("current_email_section")


def test_live_first_setup_order_puts_live_rebuild_before_latest_artifacts():
    order = pool_order("sp500_setups", "live-first")
    assert order.index("live_sp500_gainer_seeds") < order.index("latest_sp500_ranked_candidates")
    assert order.index("current_email_section") > order.index("core_watchlist_selected")


def test_live_first_emerging_order_puts_live_market_before_current_email():
    order = pool_order("emerging_leaders", "live-first")
    assert order.index("live_market_gainers_json") < order.index("current_email_section")


def test_order_pool_promotes_live_duplicate_source_in_live_first():
    rows = [
        {"ticker": "AAPL", "fill_pool_name": "current_email_section", "available_source_pools": ["current_email_section", "live_gainers"], "rank": 1},
        {"ticker": "MSFT", "fill_pool_name": "current_email_section", "rank": 2},
    ]
    ordered = order_pool(rows, section="sp500_movers", selection_mode="live-first")
    assert ordered[0]["ticker"] == "AAPL"
    assert ordered[0]["selected_source_pool"] == "live_gainers"
    assert ordered[0]["live_market_data_used"] is True


def test_cache_first_preserves_cache_priority():
    rows = [
        {"ticker": "AAPL", "fill_pool_name": "live_gainers", "rank": 1},
        {"ticker": "MSFT", "fill_pool_name": "current_email_section", "rank": 2},
    ]
    ordered = order_pool(rows, section="sp500_movers", selection_mode="cache-first")
    assert ordered[0]["ticker"] == "MSFT"
