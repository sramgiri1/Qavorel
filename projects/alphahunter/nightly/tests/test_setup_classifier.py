from projects.alphahunter.nightly.research_plans.setup_classifier import classify_setup


def test_setup_classifier_maps_buy_breakout_to_breakout_watch():
    setup = classify_setup({"signal": "BUY", "positive_drivers": ["breakout confirmation"]}, {}, {"sector_group": "Software"}, {}, {})
    assert setup.setup_type == "Breakout Watch"
    assert setup.setup_family == "breakout"


def test_setup_classifier_maps_overextended_to_pullback():
    setup = classify_setup({"signal": "BUY"}, {"technical_confirmation_label": "Overextended Risk"}, {}, {}, {})
    assert setup.setup_type == "Pullback Setup"
    assert setup.setup_actionability == "waiting_for_pullback"


def test_setup_classifier_maps_sell_review():
    setup = classify_setup({"signal": "SELL_REVIEW"}, {}, {}, {}, {})
    assert setup.setup_type == "Deterioration Review"
    assert setup.setup_family == "risk_review"


def test_setup_classifier_identifies_continuation():
    setup = classify_setup(
        {"signal": "WATCH"},
        {"trend_score": 90, "volume_confirmation_score": 80, "volatility_risk_score": 20},
        {},
        {},
        {},
    )
    assert setup.setup_type == "Continuation"


def test_setup_classifier_identifies_reversal():
    setup = classify_setup(
        {"signal": "WATCH"},
        {"trend_score": 40, "top_positive_technical_factors": ["macd_improving"]},
        {},
        {},
        {},
    )
    assert setup.setup_type == "Reversal"
