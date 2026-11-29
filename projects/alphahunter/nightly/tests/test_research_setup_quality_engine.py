import json
from pathlib import Path

from projects.alphahunter.nightly.research_plans.atr_realism import apply_atr_realism
from projects.alphahunter.nightly.research_plans.plan_actionability import apply_plan_actionability
from projects.alphahunter.nightly.research_plans.relative_strength import apply_relative_strength
from projects.alphahunter.nightly.research_plans.research_setup_quality import apply_beginner_sections, build_research_setup_quality_payload
from projects.alphahunter.nightly.research_plans.reward_risk_matrix import apply_reward_risk_matrix
from projects.alphahunter.nightly.research_plans.volume_confirmation import apply_volume_confirmation


def _records(start=100.0, step=1.0, days=80):
    return [
        {
            "date": f"2026-01-{(idx % 28) + 1:02d}",
            "open": start + idx * step,
            "high": start + idx * step + 1,
            "low": start + idx * step - 1,
            "close": start + idx * step,
            "adjusted_close": start + idx * step,
            "volume": 1_000_000 + idx * 1000,
        }
        for idx in range(days)
    ]


def _card(**overrides):
    card = {
        "ticker": "ABC",
        "plan_status": "generated",
        "plan_status_detail": "Entry Zone Active",
        "signal": "WATCH",
        "setup_type": "Pullback Setup",
        "setup_family": "pullback",
        "current_price": 100.0,
        "ideal_entry_low": 98.0,
        "ideal_entry_mid": 100.0,
        "ideal_entry_high": 102.0,
        "target_1": 108.0,
        "target_2": 116.0,
        "invalidation_level": 94.0,
        "reward_risk_target_1": 1.33,
        "reward_risk_target_2": 2.67,
        "technical_context": {"trend_score": 85, "top_positive_technical_factors": ["price_above_sma_50"]},
        "caution_bullets": ["Confirm latest price before using levels."],
    }
    card.update(overrides)
    return card


def test_atr_check_labels_realistic_stop_and_target():
    result = apply_atr_realism(_card(), 4.0, 4.0)
    assert result["atr_check_label"] == "Realistic"
    assert result["entry_to_invalidation_atr"] == 1.5


def test_atr_check_flags_too_tight_and_too_wide():
    tight = apply_atr_realism(_card(invalidation_level=98.0), 4.0, 4.0)
    wide = apply_atr_realism(_card(invalidation_level=80.0), 4.0, 4.0)
    assert tight["atr_check_label"] == "Too Tight"
    assert wide["atr_check_label"] == "Too Wide"


def test_atr_check_flags_current_price_far_from_entry():
    result = apply_atr_realism(_card(current_price=130.0, ideal_entry_high=102.0), 4.0, 4.0)
    assert result["atr_check_label"] == "Current Price Too Far From Entry"


def test_volume_confirmation_labels_strong_weak_and_spike():
    strong = apply_volume_confirmation(
        _card(),
        {"volume_confirmation_score": 90, "volume_signals": ["obv_rising", "cmf_positive", "vpt_rising", "vwap_support", "volume_confirmed"]},
        _records(),
    )
    weak = apply_volume_confirmation(_card(), {"volume_confirmation_score": 20, "volume_signals": ["obv_falling", "cmf_negative"]}, _records())
    spike_records = _records()
    spike_records[-1]["volume"] = 10_000_000
    spike = apply_volume_confirmation(_card(), {"volume_signals": []}, spike_records)
    assert strong["volume_confirmation_label"] == "Strong"
    assert weak["volume_confirmation_label"] == "Weak"
    assert spike["volume_confirmation_label"] == "Spike Risk"


def test_relative_strength_labels_outperforming_vs_spy(tmp_path):
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "yfinance_SPY_all_1y.json").write_text(json.dumps({"ticker": "SPY", "data": {"price_history": _records(start=100, step=0.2)}}), encoding="utf-8")
    config = {"input_files": {"provider_cache_dir": str(cache)}, "price_levels": {"minimum_price_history_days": 20, "use_adjusted_close": True, "fallback_to_close": True}}
    result = apply_relative_strength(_card(), _records(start=100, step=1.0), {}, config)
    assert result["relative_strength_label"] in {"Leader", "Outperforming"}
    assert result["benchmark_sources"]["market"] == "SPY local price history"


def test_relative_strength_marks_unknown_without_fetching(tmp_path):
    config = {"input_files": {"provider_cache_dir": str(tmp_path / "cache")}, "price_levels": {"minimum_price_history_days": 20}}
    result = apply_relative_strength(_card(), _records(), {}, config)
    assert result["relative_strength_label"] == "Unknown"
    assert result["missing_benchmark_warnings"]


def test_reward_risk_matrix_calculates_current_and_entry_warning():
    result = apply_reward_risk_matrix(_card(current_price=114.0))
    assert result["rr_from_entry_mid_to_target_2"] == 2.67
    assert result["current_price_rr_label"] == "Not favorable"
    assert "wait for entry zone" in result["reward_risk_warning"].lower()


def test_plan_actionability_labels_entry_pullback_deep_breakout():
    active = apply_plan_actionability(_card(plan_status_detail="Entry Zone Active"))
    pullback = apply_plan_actionability(_card(plan_status_detail="Wait for Pullback"))
    deep = apply_plan_actionability(_card(plan_status_detail="Wait for Deep Pullback"))
    breakout = apply_plan_actionability(_card(plan_status_detail="Wait for Breakout"))
    assert active["plan_actionability_label"] == "Entry Zone Active"
    assert pullback["plan_actionability_label"] == "Wait for Pullback"
    assert deep["plan_actionability_label"] == "Wait for Deep Pullback"
    assert breakout["plan_actionability_label"] == "Wait for Breakout"


def test_beginner_sections_and_quality_payload():
    card = apply_beginner_sections(
        {
            **apply_reward_risk_matrix(_card()),
            "atr_check_label": "Realistic",
            "volume_confirmation_label": "Positive",
            "relative_strength_label": "Outperforming",
            "plan_actionability_label": "Entry Zone Active",
            "plan_validation_status": "valid",
        }
    )
    payload = build_research_setup_quality_payload([card], "2026-06-01T00:00:00Z")
    assert card["trend_support_bullets"]
    assert card["entry_support_bullets"]
    assert card["confirmation_bullets"]
    assert card["risk_bullets"]
    assert card["reward_risk_bullets"]
    assert payload["status"] == "passed"
