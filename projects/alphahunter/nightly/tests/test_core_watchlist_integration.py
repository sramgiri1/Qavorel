from pathlib import Path

from projects.alphahunter.nightly.core_watchlist.core_watchlist_analyzer import apply_core_watchlist_universe
from projects.alphahunter.nightly.core_watchlist.core_watchlist_integration import run_core_watchlist
from core_watchlist_test_helpers import make_core_config


def test_core_watchlist_integration_and_analyzer_use_universe(tmp_path):
    fixture = make_core_config(tmp_path)
    result = run_core_watchlist(fixture["config_path"])
    assert result["summary"]["selected_count"] == fixture["config"]["target_count"]
    config, universe_path = apply_core_watchlist_universe({"universe_file": "old.csv"}, str(fixture["config_path"]))
    assert universe_path
    assert config["universe_file"] == universe_path
    assert Path(universe_path).exists()
