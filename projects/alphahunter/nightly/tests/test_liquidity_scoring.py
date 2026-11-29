from projects.alphahunter.nightly.core_watchlist.liquidity_scoring import score_liquidity
from core_watchlist_test_helpers import make_core_config, price_history


def test_liquidity_scoring_and_dollar_volume(tmp_path):
    config = make_core_config(tmp_path)["config"]
    score = score_liquidity(price_history(volume=6_000_000), config)
    assert score.score > 70
    assert score.median_dollar_volume_63d and score.median_dollar_volume_63d > 250_000_000
