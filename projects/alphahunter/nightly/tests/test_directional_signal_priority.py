from projects.alphahunter.nightly.directional_signals.signal_config import load_signal_config
from projects.alphahunter.nightly.directional_signals.signal_priority import count_signals, resolve_signal
from projects.alphahunter.nightly.directional_signals.signal_rules import evaluate_candidate

from directional_signal_test_helpers import make_signal_candidate, negative_catalyst, positive_catalyst


CONFIG = load_signal_config()


def test_priority_resolution_order():
    match = resolve_signal(
        [
            {"signal": "BUY", "reason": "buy", "supporting_fields": {}, "positive_drivers": [], "negative_drivers": [], "manual_checks_required": [], "blocking_issues": []},
            {"signal": "DATA_BLOCKED", "reason": "blocked", "supporting_fields": {}, "positive_drivers": [], "negative_drivers": [], "manual_checks_required": [], "blocking_issues": []},
        ]
    )
    assert match["signal"] == "DATA_BLOCKED"
    assert match["signal_strength"] == "blocked"


def test_data_blocked_overrides_buy():
    candidate = make_signal_candidate(score=95, confidence=0.9, data_quality=0.2, catalysts=[positive_catalyst()])
    assert evaluate_candidate(candidate, CONFIG)["signal"] == "DATA_BLOCKED"


def test_avoid_overrides_buy():
    candidate = make_signal_candidate(score=95, confidence=0.9, data_quality=0.9, catalysts=[positive_catalyst(), negative_catalyst()])
    assert evaluate_candidate(candidate, CONFIG)["signal"] == "AVOID"


def test_sell_overrides_hold_when_deterioration_is_severe():
    candidate = make_signal_candidate(
        score=54,
        confidence=0.74,
        data_quality=0.8,
        buckets=["confirmed_watchlist"],
        previous_score=84,
        score_change=-13,
        price_above_200dma=False,
    )
    assert evaluate_candidate(candidate, CONFIG)["signal"] == "SELL"


def test_count_signals_counts_known_signals():
    counts = count_signals([{"signal": "BUY"}, {"signal": "BUY"}, {"signal": "WATCH"}])
    assert counts["BUY"] == 2
    assert counts["WATCH"] == 1
