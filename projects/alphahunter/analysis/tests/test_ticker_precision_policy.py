from __future__ import annotations

from projects.alphahunter.analysis.ticker.ticker_precision_policy import rounded_metric, rounded_price, score_display


def test_precision_policy_rounds_report_values():
    assert rounded_price(42.826) == 42.85
    assert rounded_metric(1.118, metric="beta") == 1.12
    assert rounded_metric(1.877, metric="atr") == 1.88
    assert rounded_metric(-0.0924, metric="macd") == -0.09
    assert rounded_metric(0.7283, metric="forward_eps") == 0.73


def test_score_scale_is_explicit():
    score = score_display(78.94)
    assert score["score_display"] == "78.9 / 100"
    assert score["score_scale_max"] == 100
