from datetime import datetime, timezone

from projects.alphahunter.nightly.selection.repeat_control import apply_repeat_control


def _history(ticker="AAPL"):
    return [
        {
            "ticker": ticker,
            "section": "sp500_setups",
            "selected_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        }
    ]


def test_repeated_ticker_receives_penalty_without_fresh_reason():
    rows = [{"ticker": "AAPL", "selected_source_type": "latest_ranked_candidate", "selected_source_pool": "latest_sp500_ranked_candidates", "final_setup_score": 90}]
    adjusted = apply_repeat_control(rows, section="sp500_setups", selection_mode="live-first", config={"selection_rotation": {"enabled": True, "repeat_penalty": 15}}, history=_history())
    assert adjusted[0]["is_repeat_pick"] is True
    assert adjusted[0]["repeat_penalty_applied"] == 15
    assert adjusted[0]["final_selection_score"] < 90


def test_repeated_ticker_allowed_with_fresh_live_reason():
    rows = [{"ticker": "AAPL", "selected_source_type": "live_gainer", "selected_source_pool": "live_gainers", "final_setup_score": 90}]
    adjusted = apply_repeat_control(rows, section="sp500_setups", selection_mode="live-first", config={"selection_rotation": {"enabled": True, "repeat_penalty": 15}}, history=_history())
    assert adjusted[0]["is_repeat_pick"] is True
    assert adjusted[0]["repeat_allowed_reason"] == "fresh live mover"
    assert adjusted[0]["repeat_penalty_applied"] == 7.5


def test_no_repeat_picks_blocks_repeat_without_fresh_reason():
    rows = [{"ticker": "AAPL", "selected_source_type": "latest_ranked_candidate", "selected_source_pool": "latest_sp500_ranked_candidates", "final_setup_score": 90}]
    adjusted = apply_repeat_control(rows, section="sp500_setups", selection_mode="live-first", config={"_no_repeat_picks": True, "selection_rotation": {"enabled": True, "repeat_penalty": 15}}, history=_history())
    assert adjusted[0]["selection_blocked_by_repeat_control"] is True
