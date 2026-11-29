from __future__ import annotations

from projects.alphahunter.analysis.semantics import attach_row_decision_semantics, build_decision_semantics, structural_only_blocks_execution
from projects.alphahunter.analysis.semantics.event_reaction import analyze_event_reaction, suppress_clean_news_label
from projects.alphahunter.analysis.semantics.precision_policy import build_precision_policy
from projects.alphahunter.analysis.semantics.semantics_quality import quality_payload
from projects.alphahunter.analysis.semantics.stop_framework import build_stop_framework
from projects.alphahunter.analysis.semantics.volatility_risk import build_volatility_profile


def _crdo_style() -> dict[str, object]:
    return {
        "ticker": "CRDO",
        "company_name": "Credo Technology",
        "current_price": 217.5,
        "ideal_entry_low": 197.654,
        "ideal_entry_high": 220.7649,
        "target_1": 269.8927,
        "target_2": 300.3653,
        "invalidation_level": 86.485,
        "atr_14": 14.25,
        "readiness_status": "Weak R/R",
        "news_gate_status": "passed",
    }


def test_crdo_style_structural_invalidation_classified_correctly():
    stops = build_stop_framework(_crdo_style())
    assert stops.structural_invalidation.stop_type == "structural_invalidation"
    assert stops.structural_invalidation.valid_for_execution is False
    assert stops.tactical_stop.stop_type == "unavailable"


def test_structural_invalidation_not_used_as_tactical_stop_and_blocks_execution():
    row = _crdo_style()
    attach_row_decision_semantics(row, source_workflow="sandbox-5", broker_requested=True)
    assert structural_only_blocks_execution(row) is True
    assert row["execution_readiness"] == "Sandbox Blocked"


def test_swing_rr_unavailable_and_structural_rr_separate():
    sem = build_decision_semantics(_crdo_style(), source_workflow="ticker-analysis").to_dict()
    rr = sem["reward_risk_framework"]
    assert rr["rr_to_target_1_tactical"] is None
    assert rr["displayed_rr_basis"] == "structural_invalidation"
    assert rr["rr_to_target_1_structural"] == 0.4


def test_tactical_stop_generated_only_when_valid():
    row = {**_crdo_style(), "tactical_invalidation": 204.0, "atr_14": 4.0}
    stops = build_stop_framework(row)
    assert stops.tactical_stop.valid_for_execution is True
    assert stops.primary_execution_stop_type == "tactical_stop"


def test_trend_view_separated_from_trade_action_and_execution_readiness():
    payload = {"ticker": "CRDO", "qavorel_grades": {"Overall Qavorel View": "Neutral Bullish"}, "setup_plan": _crdo_style(), "quote": {"current_price": 217.5}}
    sem = build_decision_semantics(payload, source_workflow="ticker-analysis").to_dict()
    assert sem["trend_view"] == "Neutral Bullish"
    assert sem["trade_action"] != sem["trend_view"]
    assert sem["execution_readiness"] == "Research Only"


def test_post_event_positive_result_with_negative_reaction_warns_and_suppresses_news_passed():
    news = {"status": "checked", "news_gate_status": "passed", "positive_count": 1, "top_headlines": [{"headline": "Company raises guidance", "source": "fixture"}]}
    reaction = analyze_event_reaction(news, {"current_price": 90}, [{"close": 100}])
    assert reaction.post_event_risk_label == "elevated"
    assert reaction.catalyst_action == "Post-Event Reaction Risk"
    assert suppress_clean_news_label(news, reaction) != "passed"


def test_false_precision_rounded_in_policy():
    policy = build_precision_policy(_crdo_style(), high_volatility=True)
    assert policy.user_facing_levels["ideal_entry_low"] == "$197.50"
    assert policy.user_facing_levels["target_1"] == "$270.00"
    assert policy.false_precision_corrected is True


def test_high_beta_high_atr_gets_volatility_warning():
    profile = build_volatility_profile({"current_price": 100, "atr_14": 8, "beta": 2.4})
    assert profile.volatility_risk_label in {"High Volatility", "Extreme Volatility"}
    assert profile.warnings


def test_analyst_target_context_does_not_override_technical_setup():
    payload = {"ticker": "AAPL", "setup_plan": {**_crdo_style(), "ticker": "AAPL"}, "quote": {"current_price": 217.5}, "fundamentals": {"target_mean_price": 500, "target_high_price": 600, "provider": "fixture"}}
    sem = build_decision_semantics(payload, source_workflow="ticker-analysis").to_dict()
    assert sem["analyst_target_context"]["analyst_target_average"] == 500
    assert sem["trade_action"] != "Entry Ready"


def test_semantics_quality_fails_rr_without_stop_type():
    sem = build_decision_semantics(_crdo_style(), source_workflow="ticker-analysis").to_dict()
    sem["reward_risk_framework"]["displayed_rr_basis"] = ""
    result = quality_payload(sem)
    assert "rr_without_stop_type" in result["failures"]
