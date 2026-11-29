from pathlib import Path

from projects.alphahunter.nightly.research_plans.price_history_loader import load_price_history_bundle
from projects.alphahunter.nightly.research_plans.price_level_engine import calculate_price_levels

from research_plan_test_helpers import config, history, write_json


def test_price_level_engine_calculates_atr_and_levels(tmp_path):
    cfg = config(tmp_path)
    write_json(Path(cfg["input_files"]["provider_cache_dir"]) / "yfinance_ABC_all_1y.json", {"ticker": "ABC", "data": {"price_history": history()}})
    write_json(Path(cfg["input_files"]["freshness_json"]), {"candidate_freshness": [{"ticker": "ABC", "price_stale": False}]})
    bundle = load_price_history_bundle("ABC", {"ticker": "ABC"}, cfg)
    levels = calculate_price_levels(bundle, cfg)
    assert levels.atr_14 and levels.atr_14 > 0
    assert levels.nearest_support is not None
    assert levels.current_price is not None

