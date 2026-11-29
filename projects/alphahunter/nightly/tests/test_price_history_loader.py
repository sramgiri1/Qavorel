from pathlib import Path

from projects.alphahunter.nightly.research_plans.price_history_loader import load_price_history_bundle

from research_plan_test_helpers import config, history, write_json


def test_price_history_loader_uses_local_ohlcv_only(tmp_path):
    cfg = config(tmp_path)
    write_json(Path(cfg["input_files"]["provider_cache_dir"]) / "yfinance_ABC_all_1y.json", {"ticker": "ABC", "data": {"price_history": history()}})
    write_json(Path(cfg["input_files"]["freshness_json"]), {"candidate_freshness": [{"ticker": "ABC", "price_stale": False}]})
    bundle = load_price_history_bundle("ABC", {"ticker": "ABC"}, cfg)
    assert bundle.dataframe_ready
    assert bundle.provider_calls_made == 0
    assert bundle.fmp_calls_made == 0
    assert bundle.adjusted_close_used

