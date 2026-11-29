from projects.alphahunter.automation.digest.digest_types import DigestDataBundle, DigestSection, DigestStatus
from projects.alphahunter.nightly.requested_count_fill import fill_candidate_pool
from projects.alphahunter.nightly.requested_count_fill import fill_engine
from projects.alphahunter.nightly.requested_count_fill.fill_engine import run_fill_engine


def _sp500_candidate(ticker: str, rank: int, *, complete: bool = True):
    row = {
        "ticker": ticker,
        "company_name": f"{ticker} Corp",
        "sector": "Information Technology",
        "signal": "WATCH",
        "setup_type": "Balanced Setup",
        "plan_status": "Wait for Pullback",
        "complete_research_setup": True,
        "plan_geometry_status": "valid",
        "current_price": 105.0,
        "price_freshness": "fresh",
        "entry_zone": "$98.00 - $102.00",
        "target_1": 116.0,
        "target_2": 126.0,
        "invalidation": 92.0,
        "rr_from_current_price_to_target_2": 1.62,
        "time_horizon": "5-21 trading days",
        "activation_trigger": "Watch for price to enter $98.00 - $102.00.",
        "atr_check": "Realistic",
        "volume_confirmation": "Positive",
        "relative_strength": "Mixed, longer-term outperforming peer group",
        "rank": rank,
    }
    if not complete:
        row.pop("target_1")
        row.pop("current_price")
        row.pop("price_freshness")
    return row


def _emerging_candidate(ticker: str, rank: int, *, complete: bool = True):
    row = {
        "ticker": ticker,
        "company_name": f"{ticker} Corp",
        "theme": "AI Infrastructure / Datacenter Hardware",
        "sector": "Information Technology",
        "completion_status": "complete",
        "setup_type": "Pre-Breakout Base",
        "pre_breakout_stage": "Near breakout",
        "current_price": 98.0,
        "breakout_level": 100.0,
        "trigger_price": 100.5,
        "entry_zone": "$100.50 - $102.00",
        "target_1": 108.0,
        "target_2": 116.0,
        "invalidation_level": 92.0,
        "reward_risk_from_current": 3.0,
        "time_horizon": "5-21 trading days",
        "activation_trigger": "Watch for close above $100.00 on above-normal volume.",
        "base_quality_score": 72,
        "atr_check": "Realistic",
        "volume_confirmation": "Positive accumulation",
        "relative_strength": "Outperforming",
        "rank": rank,
    }
    if not complete:
        row.pop("target_1")
        row.pop("current_price")
    return row


def _bundle(sp500_rows, emerging_rows, mover_count=5, *, live_gainers=None, core_rows=None):
    movers = [{"ticker": f"M{i}", "company_name": f"Mover {i}", "current_price": 100 + i, "rank": i} for i in range(1, mover_count + 1)]
    return DigestDataBundle(
        generated_at="2026-06-02T12:00:00Z",
        status=DigestStatus(generated_at="2026-06-02T12:00:00Z"),
        raw={
            "sp500_top_picks_json": {"ranked_candidates": sp500_rows},
            "emerging_leaders_json": {"ranked_candidates": emerging_rows},
            "sp500_movers_json": {"movers": movers},
            "live_sp500_gainers_json": {"gainers": live_gainers or []},
            "core_watchlist_json": {"selected": core_rows or []},
        },
    )


def _sections():
    return [
        DigestSection("sp500_movers", "S&P 500 Top Movers", "movers"),
        DigestSection("sp500_top5", "S&P 500 Top Setups", "sp500_top5"),
        DigestSection("emerging_leaders", "Emerging Leaders", "emerging_leaders"),
    ]


def _config():
    return {
        "_sp500_nightly_enabled": True,
        "_sp500_top5_enabled": True,
        "_emerging_leaders_enabled": True,
        "_sp500_mover_count": 5,
        "_sp500_setup_count": 5,
        "_emerging_count": 5,
        "_fill_mode": "research",
        "_require_news_for_analysis": False,
        "requested_count_fill": {
            "enabled": True,
            "required_for_email_send": True,
            "batch_size": 25,
            "max_sp500_pool_size": 20,
            "max_emerging_pool_size": 20,
        },
    }


def test_fill_engine_continues_past_first_five_candidates():
    sp500 = [_sp500_candidate(f"S{i}", i, complete=i > 5) for i in range(1, 11)]
    emerging = [_emerging_candidate(f"E{i}", i, complete=i > 5) for i in range(1, 11)]
    sections = _sections()

    result = run_fill_engine(_config(), _bundle(sp500, emerging), sections, run_id="test-fill")

    assert result.status == "filled"
    assert result.sections["sp500_movers"].filled_count == 5
    assert [item["ticker"] for item in sections[1].items] == ["S6", "S7", "S8", "S9", "S10"]
    assert [item["ticker"] for item in sections[2].items] == ["E6", "E7", "E8", "E9", "E10"]
    assert result.heartbeat_path


def test_fill_engine_blocks_when_requested_count_cannot_be_filled():
    sp500 = [_sp500_candidate(f"S{i}", i, complete=i > 5) for i in range(1, 11)]
    emerging = [_emerging_candidate(f"E{i}", i, complete=i > 5) for i in range(1, 8)]

    result = run_fill_engine(_config(), _bundle(sp500, emerging), _sections(), run_id="test-block")

    assert result.sections["sp500_setups"].filled_count == 5
    assert result.sections["emerging_leaders"].filled_count == 2
    assert result.sections["emerging_leaders"].terminal_reason
    assert result.errors


def test_movers_expand_from_saved_output_to_live_gainers():
    live_gainers = [
        {"ticker": f"LG{i}", "company_name": f"Live Gainer {i}", "current_price": 100 + i, "percent_change": 6 - i * 0.1, "rank": i}
        for i in range(1, 8)
    ]

    sections = _sections()
    result = run_fill_engine(_config(), _bundle([], [], mover_count=1, live_gainers=live_gainers), sections, run_id="test-movers")

    assert result.sections["sp500_movers"].filled_count == 5
    assert [item["ticker"] for item in sections[0].items] == ["M1", "LG1", "LG2", "LG3", "LG4"]
    pools = {pool["pool_name"] for pool in result.sections["sp500_movers"].pools_scanned}
    assert "latest_sp500_movers" in pools
    assert "live_gainers" in pools


def test_live_first_movers_scan_live_gainers_before_latest_output():
    live_gainers = [
        {"ticker": f"LG{i}", "company_name": f"Live Gainer {i}", "current_price": 100 + i, "percent_change": 6 - i * 0.1, "rank": i}
        for i in range(1, 7)
    ]
    config = _config()
    config["_provider_mode"] = "live"
    config["_selection_mode"] = "live-first"

    sections = _sections()
    sp500 = [_sp500_candidate(f"S{i}", i, complete=True) for i in range(1, 6)]
    emerging = [_emerging_candidate(f"E{i}", i, complete=True) for i in range(1, 6)]
    result = run_fill_engine(config, _bundle(sp500, emerging, mover_count=5, live_gainers=live_gainers), sections, run_id="test-live-first-movers")

    assert result.status == "filled"
    assert [item["ticker"] for item in sections[0].items[:5]] == ["LG1", "LG2", "LG3", "LG4", "LG5"]
    assert all(item.get("selected_source_pool") == "live_gainers" for item in sections[0].items)
    assert all(item.get("selection_evidence") for item in sections[0].items)


def test_live_first_strict_fails_when_only_current_email_section_selected(monkeypatch):
    monkeypatch.setattr(fill_candidate_pool, "_read_json", lambda path: {})
    sections = _sections()
    sections[0].items = [{"ticker": f"C{i}", "company_name": f"Cached {i}", "current_price": 100 + i, "rank": i} for i in range(1, 6)]
    config = _config()
    config["_provider_mode"] = "live"
    config["_selection_mode"] = "live-first"
    config["_require_live_selection_sources"] = True

    result = run_fill_engine(config, _bundle([], [], mover_count=0), sections, run_id="test-live-first-strict")

    assert result.status == "failed_internal_error"
    assert result.errors


def test_setup_fill_repairs_core_watchlist_when_saved_output_is_empty():
    core_rows = [
        {"ticker": f"C{i}", "company_name": f"Core {i}", "sector": "Industrials", "latest_price": 50 + i, "rank": i}
        for i in range(1, 7)
    ]

    sections = _sections()
    result = run_fill_engine(_config(), _bundle([], [], core_rows=core_rows), sections, run_id="test-core-repair")

    assert result.status == "exhausted_all_pools"
    assert result.sections["sp500_setups"].filled_count == 5
    assert result.sections["sp500_setups"].candidates_repaired >= 5
    assert [item["ticker"] for item in sections[1].items] == ["C1", "C2", "C3", "C4", "C5"]
    assert all(item.get("fill_repair_generated_plan") for item in sections[1].items)


def test_research_fill_does_not_require_news_when_not_requested():
    sp500 = [_sp500_candidate(f"N{i}", i, complete=True) for i in range(1, 6)]
    for row in sp500:
        row["latest_news_checked"] = False
        row["news_gate_status"] = "unavailable"

    result = run_fill_engine(_config(), _bundle(sp500, []), _sections(), run_id="test-news-research")

    assert result.sections["sp500_setups"].filled_count == 5
    assert "research fill allowed" in result.sections["sp500_setups"].news_gate_influence


def test_research_fill_excludes_news_blocked_repaired_candidates(monkeypatch):
    sp500 = [_sp500_candidate(f"P{i}", i, complete=True) for i in range(1, 3)]
    core_rows = [
        {"ticker": ticker, "company_name": f"{ticker} Corp", "sector": "Industrials", "latest_price": 50 + index, "rank": index}
        for index, ticker in enumerate(["B1", "B2", "B3", "C1", "C2", "C3"], start=1)
    ]
    news = {
        **{
            f"P{i}": {
                "ticker": f"P{i}",
                "latest_news_checked": True,
                "provider_status": "succeeded",
                "news_gate_status": "passed",
                "catalyst_risk_label": "Clear",
                "catalyst_action": "allow_sandbox",
                "severe_negative_count": 0,
            }
            for i in range(1, 3)
        },
        **{
            ticker: {
                "ticker": ticker,
                "latest_news_checked": True,
                "provider_status": "succeeded",
                "news_gate_status": "blocked",
                "catalyst_risk_label": "Severe Negative Catalyst",
                "catalyst_action": "block_sandbox",
                "severe_negative_count": 1,
            }
            for ticker in ["B1", "B2", "B3"]
        },
        **{
            ticker: {
                "ticker": ticker,
                "latest_news_checked": True,
                "provider_status": "succeeded",
                "news_gate_status": "passed",
                "catalyst_risk_label": "Clear",
                "catalyst_action": "allow_sandbox",
                "severe_negative_count": 0,
            }
            for ticker in ["C1", "C2", "C3"]
        },
    }
    monkeypatch.setattr(fill_engine, "_latest_news_summary_by_ticker", lambda: news)
    config = _config()
    config["_news_catalyst_check_enabled"] = True

    sections = _sections()
    result = run_fill_engine(config, _bundle(sp500, [], core_rows=core_rows), sections, run_id="test-news-blocked-fill")

    assert result.sections["sp500_setups"].filled_count == 5
    selected = [item["ticker"] for item in sections[1].items]
    assert set(selected) == {"P1", "P2", "C1", "C2", "C3"}
    assert not {"B1", "B2", "B3"} & set(selected)


def test_sandbox_fill_requires_news_gate_when_enabled():
    sp500 = [_sp500_candidate(f"SB{i}", i, complete=True) for i in range(1, 6)]
    for row in sp500:
        row["plan_status"] = "Entry Zone Active"
        row["current_price"] = 100.0
        row["entry_zone"] = "$98.00 - $102.00"
        row["ideal_entry_low"] = 98.0
        row["ideal_entry_high"] = 102.0
        row["latest_news_checked"] = False
        row["news_gate_status"] = "unavailable"
    config = _config()
    config["_fill_mode"] = "sandbox"
    config["_require_news_for_sandbox"] = True

    result = run_fill_engine(config, _bundle(sp500, []), _sections(), run_id="test-news-sandbox")

    assert result.status == "exhausted_all_pools"
    assert result.sections["sp500_setups"].filled_count == 0
    assert "news gate filtered" in result.sections["sp500_setups"].news_gate_influence


def test_continue_until_filled_ignores_runtime_warning_when_candidates_exist():
    sp500 = [_sp500_candidate(f"R{i}", i, complete=True) for i in range(1, 6)]
    emerging = [_emerging_candidate(f"RE{i}", i, complete=True) for i in range(1, 6)]
    config = _config()
    config["_continue_until_filled"] = True
    config["_max_runtime_minutes"] = 0.000001

    result = run_fill_engine(config, _bundle(sp500, emerging), _sections(), run_id="test-runtime-warning")

    assert result.status == "filled"
