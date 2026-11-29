from projects.alphahunter.nightly.research_plans.plan_math_validator import apply_plan_math_guardrails


def _card(**overrides):
    card = {
        "ticker": "ABC",
        "plan_status": "generated",
        "signal": "BUY",
        "setup_type": "Balanced Setup",
        "entry_style": "Balanced Entry",
        "current_price": 100.0,
        "ideal_entry_low": 98.0,
        "ideal_entry_mid": 100.0,
        "ideal_entry_high": 102.0,
        "target_1": 108.0,
        "target_2": 116.0,
        "stretch_target": 124.0,
        "invalidation_level": 94.0,
        "risk_per_share": 6.0,
        "reward_risk_target_1": 1.33,
        "reward_risk_target_2": 2.67,
        "warnings": [],
        "errors": [],
    }
    card.update(overrides)
    return card


def test_plan_status_entry_zone_active():
    result = apply_plan_math_guardrails(_card(), 4.0, {})
    assert result["plan_status_detail"] == "Entry Zone Active"
    assert result["is_current_price_inside_entry_zone"] is True
    assert result["plan_validation_status"] == "valid"


def test_plan_status_wait_for_pullback():
    result = apply_plan_math_guardrails(_card(current_price=104.0, ideal_entry_high=102.0), 4.0, {})
    assert result["plan_status_detail"] == "Wait for Pullback"


def test_plan_status_wait_for_deep_pullback_and_note():
    result = apply_plan_math_guardrails(_card(current_price=125.0, ideal_entry_high=102.0, target_1=108.0), 4.0, {})
    assert result["plan_status_detail"] == "Wait for Deep Pullback"
    assert "planned entry zone" in result["plan_geometry_note"]


def test_target_below_current_rejected_for_active_plan():
    result = apply_plan_math_guardrails(_card(current_price=100.0, target_1=99.0, target_2=116.0), 4.0, {})
    assert result["plan_status"] == "invalid"
    assert result["plan_status_detail"] == "Invalid Plan Geometry"


def test_target_below_current_allowed_for_deep_pullback():
    result = apply_plan_math_guardrails(_card(current_price=125.0, ideal_entry_high=102.0, target_1=108.0, target_2=116.0), 4.0, {})
    assert result["plan_status"] == "generated"
    assert result["plan_status_detail"] == "Wait for Deep Pullback"
    assert result["plan_validation_status"] == "valid_with_warnings"


def test_invalidation_must_be_below_entry_low():
    result = apply_plan_math_guardrails(_card(invalidation_level=99.0), 4.0, {})
    assert result["plan_status"] == "invalid"
    assert any("Invalidation level" in error for error in result["errors"])


def test_high_reward_risk_warning():
    result = apply_plan_math_guardrails(_card(reward_risk_target_2=7.1), 4.0, {})
    assert result["high_rr_sanity_warning"] is True
    assert result["plan_validation_status"] == "valid_with_warnings"


def test_sell_review_uses_risk_review_only():
    result = apply_plan_math_guardrails(
        _card(signal="SELL_REVIEW", setup_type="Deterioration Review", target_1=None, target_2=None, reward_risk_target_1=None, reward_risk_target_2=None),
        4.0,
        {},
    )
    assert result["plan_status_detail"] == "Risk Review Only"
    assert result["plan_validation_status"] == "valid"
