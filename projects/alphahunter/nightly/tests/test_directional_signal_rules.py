from projects.alphahunter.nightly.directional_signals.signal_config import load_signal_config
from projects.alphahunter.nightly.directional_signals.signal_rules import evaluate_candidate

from directional_signal_test_helpers import make_signal_candidate, negative_catalyst, positive_catalyst


CONFIG = load_signal_config()


def _signal(candidate):
    return evaluate_candidate(candidate, CONFIG)["signal"]


def test_data_blocked_rule_works():
    candidate = make_signal_candidate(score=90, confidence=0.9, data_quality=0.2, catalysts=[positive_catalyst()])
    assert _signal(candidate) == "DATA_BLOCKED"


def test_avoid_rule_works():
    candidate = make_signal_candidate(
        score=90,
        confidence=0.9,
        data_quality=0.9,
        buckets=["high_risk", "breakout_watch"],
        catalysts=[negative_catalyst("legal_regulatory_risk")],
    )
    assert _signal(candidate) == "AVOID"


def test_strong_buy_rule_works():
    candidate = make_signal_candidate(
        score=91,
        confidence=0.86,
        data_quality=0.88,
        buckets=["rising_candidates", "breakout_watch", "volume_surge_watch", "confirmed_watchlist"],
        catalysts=[positive_catalyst()],
    )
    assert _signal(candidate) == "STRONG_BUY"


def test_buy_rule_works():
    candidate = make_signal_candidate(score=80, confidence=0.75, data_quality=0.72, buckets=["rising_candidates", "breakout_watch"])
    assert _signal(candidate) == "BUY"


def test_watch_rule_works():
    candidate = make_signal_candidate(score=66, confidence=0.5, data_quality=0.8, buckets=[])
    assert _signal(candidate) == "WATCH"


def test_hold_rule_works():
    candidate = make_signal_candidate(score=72, confidence=0.72, data_quality=0.78, buckets=["confirmed_watchlist"], previous_score=82, score_change=-2)
    assert _signal(candidate) == "HOLD"


def test_sell_review_rule_works():
    candidate = make_signal_candidate(score=73, confidence=0.74, data_quality=0.8, buckets=["confirmed_watchlist"], previous_score=85, score_change=-9)
    assert _signal(candidate) == "SELL_REVIEW"


def test_sell_rule_works():
    mild_negative = {
        "ticker": "TEST",
        "category": "analyst_negative",
        "sentiment_label": "negative",
        "catalyst_score_impact": 0.0,
        "risk_score_impact": -2.0,
    }
    candidate = make_signal_candidate(
        score=55,
        confidence=0.72,
        data_quality=0.78,
        buckets=["confirmed_watchlist"],
        previous_score=84,
        score_change=-13,
        catalysts=[mild_negative],
        price_above_200dma=False,
    )
    assert _signal(candidate) == "SELL"


def test_needs_review_rule_works():
    candidate = make_signal_candidate(score=82, confidence=0.75, data_quality=0.8, earnings_days=3)
    assert _signal(candidate) == "NEEDS_REVIEW"


def test_partial_data_warning_alone_does_not_create_avoid():
    candidate = make_signal_candidate(
        score=82,
        confidence=0.78,
        data_quality=0.85,
        risk_flags=["partial_data_fetch_warning"],
        buckets=["rising_candidates", "breakout_watch"],
    )
    assert _signal(candidate) == "NEEDS_REVIEW"


def test_single_negative_free_cash_flow_alone_does_not_create_avoid():
    candidate = make_signal_candidate(
        score=82,
        confidence=0.78,
        data_quality=0.85,
        risk_flags=["negative_free_cash_flow"],
        buckets=["rising_candidates", "breakout_watch"],
    )
    assert _signal(candidate) == "NEEDS_REVIEW"
