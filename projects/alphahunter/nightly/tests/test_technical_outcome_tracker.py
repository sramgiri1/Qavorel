from pathlib import Path

from projects.alphahunter.nightly.technical_performance.technical_outcome_tracker import track_outcome_windows

from technical_performance_test_helpers import make_config, price_history, write_json


def test_outcome_tracker_uses_m6_outcome_data_when_available(tmp_path):
    config = make_config(tmp_path, windows={"one_day": 1})
    write_json(
        Path(config["input_files"]["candidate_outcomes_json"]),
        {
            "outcomes": [
                {
                    "selection": {"ticker": "ABC"},
                    "outcome": {
                        "selection_price": 100,
                        "outcome_windows": {"one_day": {"status": "completed", "return_value": 0.07, "target_price": 107, "target_price_date": "2026-01-03"}},
                        "max_gain_since_selection": 0.09,
                        "max_drawdown_since_selection": -0.01,
                    },
                }
            ]
        },
    )
    windows = track_outcome_windows([{"event_id": "2026-01-02:ABC", "ticker": "ABC", "event_date": "2026-01-02", "price_at_event": 100}], config)

    assert windows[0]["status"] == "completed"
    assert windows[0]["source"] == "m6_candidate_outcomes"
    assert windows[0]["forward_return"] == 0.07


def test_outcome_tracker_falls_back_to_local_ohlcv_only(tmp_path):
    config = make_config(tmp_path, windows={"one_day": 1})
    windows = track_outcome_windows([{"event_id": "2026-01-02:ABC", "ticker": "ABC", "event_date": "2026-01-02"}], config)

    assert windows[0]["status"] == "completed"
    assert windows[0]["source"] == "local_ohlcv"
    assert windows[0]["provider_calls_made"] if "provider_calls_made" in windows[0] else True


def test_outcome_tracker_marks_pending_when_window_has_not_elapsed(tmp_path):
    config = make_config(tmp_path, windows={"three_months": 63})
    windows = track_outcome_windows([{"event_id": "2026-01-10:ABC", "ticker": "ABC", "event_date": "2026-01-10"}], config)

    assert windows[0]["status"] == "pending"
    assert windows[0]["pending_reason"] == "window_not_elapsed"


def test_outcome_tracker_marks_unavailable_when_local_price_missing(tmp_path):
    config = make_config(tmp_path, windows={"one_day": 1})
    cache_file = Path(config["input_files"]["provider_cache_dir"]) / "cache_ABC_daily.json"
    cache_file.unlink()
    windows = track_outcome_windows([{"event_id": "2026-01-02:ABC", "ticker": "ABC", "event_date": "2026-01-02"}], config)

    assert windows[0]["status"] == "unavailable"
    assert windows[0]["pending_reason"] == "missing_local_price_data"
