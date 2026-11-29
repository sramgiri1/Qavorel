from pathlib import Path

from projects.alphahunter.nightly.core_watchlist.core_watchlist_builder import build_core_watchlist
from projects.alphahunter.nightly.core_watchlist.core_watchlist_renderer import write_core_watchlist_outputs
from core_watchlist_test_helpers import make_core_config


def test_core_watchlist_renderer_writes_json_csv_universe(tmp_path):
    fixture = make_core_config(tmp_path)
    payload = build_core_watchlist(fixture["config"])
    paths = write_core_watchlist_outputs(payload, fixture["config"])
    assert Path(paths["core_watchlist_json"]).exists()
    assert Path(paths["core_watchlist_csv"]).exists()
    assert Path(paths["core_watchlist_universe_txt"]).read_text().startswith("ticker,name_optional")
