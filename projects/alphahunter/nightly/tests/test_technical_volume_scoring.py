from projects.alphahunter.nightly.core_watchlist.liquidity_scoring import score_liquidity
from projects.alphahunter.nightly.core_watchlist.technical_volume_scoring import score_technical_volume
from core_watchlist_test_helpers import make_core_config, price_history


def test_technical_volume_scoring_uses_existing_m18_data(tmp_path):
    config = make_core_config(tmp_path)["config"]
    liquidity = score_liquidity(price_history(), config)
    payload = {"signals": [{"ticker": "AAA", "volume_signals": {"obv_rising": True, "cmf_positive": True, "volume_confirmed": True, "vwap_support": True}}]}
    score = score_technical_volume("AAA", payload, liquidity)
    assert score.score > 70
    assert score.volume_confirmed is True
