from __future__ import annotations

from projects.alphahunter.analysis.ticker.ticker_setup_plan import build_setup_plan


def test_breakout_trigger_display_and_activation_text_match():
    technical = {
        "status": "available",
        "current_price": 42.8,
        "atr_14": 1.877,
        "recent_swing_high": 45.83,
        "recent_swing_low": 30.0,
        "sma_20": 41.6,
        "sma_50": 41.0,
        "sma_200": 35.0,
        "trend_regime_label": "constructive",
    }
    setup = build_setup_plan(technical, {"volume_confirmation_label": "normal volume"}, {"relative_strength_label": "strong"})
    if "breakout above" in setup["activation_trigger"]:
        assert setup["breakout_trigger_display"] in setup["activation_trigger"]


def test_setup_semantics_entry_zone_edge_status():
    technical = {
        "status": "available",
        "current_price": 42.8,
        "atr_14": 1.877,
        "recent_swing_high": 45.83,
        "recent_swing_low": 30.0,
        "sma_20": 41.6,
        "sma_50": 41.0,
        "sma_200": 35.0,
        "trend_regime_label": "constructive",
    }
    setup = build_setup_plan(technical, {"volume_confirmation_label": "normal volume"}, {"relative_strength_label": "strong"})
    assert setup["active_setup_variant"] in {"pullback_entry_zone", "breakout"}
    assert setup["setup_variant_action"]
