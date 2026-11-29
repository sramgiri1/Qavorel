from __future__ import annotations

from projects.alphahunter.analysis.ticker.ticker_reward_risk_validation import classify_setup_variant, rr, validate_reward_risk


def _axgn_setup(displayed_rr: float = 1.44) -> dict[str, object]:
    return {
        "current_price": 42.80,
        "ideal_entry_low": 40.66,
        "ideal_entry_high": 42.75,
        "target_1": 47.90,
        "target_2": 50.50,
        "tactical_invalidation": 39.25,
        "structural_invalidation": 30.00,
        "breakout_trigger": 46.00,
        "reward_risk_from_current": displayed_rr,
        "reward_risk_basis": "tactical_stop",
    }


def test_current_to_target_rr_uses_tactical_stop():
    assert rr(42.80, 47.90, 39.25) == 1.44
    assert rr(42.80, 50.50, 39.25) == 2.17


def test_displayed_rr_mismatch_fails_validation():
    validation = validate_reward_risk(_axgn_setup(displayed_rr=0.4))
    assert validation.status == "failed"
    assert any("reward_risk_mismatch" in item for item in validation.calculation_errors)


def test_current_price_near_entry_zone_high_is_edge_entry():
    variant, basis, action, warning = classify_setup_variant(_axgn_setup())
    assert variant == "pullback_entry_zone"
    assert basis == "entry_zone_high_edge"
    assert action == "Entry-zone edge / near active entry zone"
    assert warning is None


def test_pullback_and_breakout_rr_are_separate():
    validation = validate_reward_risk(_axgn_setup())
    labels = {item["label"] for item in validation.setup_variant_rr_table}
    assert "Current price to Target 1" in labels
    assert "Breakout trigger to Target 1" in labels
