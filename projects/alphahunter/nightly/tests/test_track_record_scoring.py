from projects.alphahunter.nightly.core_watchlist.track_record_scoring import score_track_record
from core_watchlist_test_helpers import make_core_config, price_history


def test_track_record_scoring(tmp_path):
    config = make_core_config(tmp_path)["config"]
    score = score_track_record(price_history(days=900), config)
    assert score.score > 0
    assert score.years_of_price_history >= 3
