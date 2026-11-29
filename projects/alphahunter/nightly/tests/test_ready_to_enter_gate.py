from projects.alphahunter.automation.digest.email_attachments import render_manifest_attachment_html, render_manifest_attachment_text
from projects.alphahunter.nightly.ready_to_enter.ready_gate import apply_ready_gate, evaluate_emerging_ready, evaluate_sp500_ready


def _sp500(**overrides):
    data = {
        "ticker": "READY",
        "company_name": "Ready Co",
        "complete_research_setup": True,
        "signal": "WATCH",
        "setup_type": "Balanced Setup",
        "plan_status": "Entry Zone Active",
        "plan_geometry_status": "valid",
        "current_price": 100.0,
        "entry_zone": "$98.00 - $102.00",
        "target_2": 116.0,
        "invalidation": 92.0,
        "atr_check": "Realistic",
        "volume_confirmation": "Positive",
        "relative_strength": "Mixed, longer-term outperforming peer group",
        "price_freshness": "Fresh",
        "rr_from_current_price_to_target_2": 2.0,
    }
    data.update(overrides)
    return data


def _emerging(**overrides):
    data = {
        "ticker": "BREAK",
        "company_name": "Breakout Co",
        "completion_status": "complete",
        "setup_type": "Pre-Breakout Base",
        "pre_breakout_stage": "Near breakout",
        "current_price": 101.0,
        "entry_zone": "$100.50 - $102.00",
        "breakout_level": 100.0,
        "trigger_price": 100.5,
        "target_2": 116.0,
        "invalidation_level": 92.0,
        "atr_check": "Realistic",
        "volume_confirmation": "Positive accumulation",
        "base_quality_score": 72,
        "reward_risk_from_current": 2.0,
        "time_horizon": "1-5 trading days",
    }
    data.update(overrides)
    return data


def test_entry_zone_active_is_ready():
    result = evaluate_sp500_ready(_sp500())
    assert result["ready_to_enter"] is True
    assert result["ready_to_enter_status"] == "Ready Now"


def test_wait_for_pullback_is_not_ready():
    result = evaluate_sp500_ready(_sp500(ticker="PULL", plan_status="Wait for Pullback", current_price=105.0, rr_from_current_price_to_target_2=2.0))
    assert result["ready_to_enter"] is False
    assert result["actionable_for_email"] is True
    assert result["actionability_status"] == "Wait for Pullback"
    assert result["next_action_condition"]
    assert result["display_eligible"] is True
    assert "Not Ready - Wait for Pullback" in result["ready_to_enter_blockers"]


def test_weak_current_rr_is_not_ready():
    result = evaluate_sp500_ready(_sp500(ticker="WEAK", rr_from_current_price_to_target_2=1.1))
    assert result["ready_to_enter"] is False
    assert "Not Ready - Weak Current R/R" in result["ready_to_enter_blockers"]


def test_active_breakout_trigger_is_ready_for_emerging():
    result = evaluate_emerging_ready(_emerging())
    assert result["ready_to_enter"] is True
    assert result["ready_to_enter_status"] == "Breakout Trigger Active"


def test_trigger_pending_emerging_is_not_ready():
    result = evaluate_emerging_ready(_emerging(ticker="PEND", current_price=98.0))
    assert result["ready_to_enter"] is False
    assert result["actionable_for_email"] is True
    assert result["actionability_status"] == "Breakout Trigger Pending"
    assert result["next_action_condition"]
    assert "Not Ready - Breakout Trigger Pending" in result["ready_to_enter_blockers"]


def test_ready_gate_sorts_ready_first_then_fills_with_waiting_candidates():
    rows = [
        _sp500(ticker="WAIT1", plan_status="Wait for Pullback", current_price=105.0, rr_from_current_price_to_target_2=2.0),
        _sp500(ticker="READY1"),
        _sp500(ticker="WAIT2", plan_status="Wait for Pullback", current_price=105.0, rr_from_current_price_to_target_2=2.0),
        _sp500(ticker="READY2", current_price=101.0),
    ]
    result = apply_ready_gate(rows, section="sp500_ready_setup", target_count=3)
    assert [item["ticker"] for item in result["display_items"]] == ["READY1", "READY2", "WAIT1"]
    assert [item["ticker"] for item in result["ready_items"]] == ["READY1", "READY2"]
    assert [item["ticker"] for item in result["display_not_ready_items"]] == ["WAIT1"]
    assert [item["ticker"] for item in result["not_ready_items"][:1]] == ["WAIT2"]


def test_emerging_gate_displays_trigger_pending_when_no_ready_names_exist():
    rows = [_emerging(ticker=f"PEND{i}", current_price=98.0) for i in range(1, 6)]
    result = apply_ready_gate(rows, section="emerging_ready_entry", target_count=5)
    assert [item["ticker"] for item in result["display_items"]] == ["PEND1", "PEND2", "PEND3", "PEND4", "PEND5"]
    assert [item["ticker"] for item in result["actionable_items"]] == ["PEND1", "PEND2", "PEND3", "PEND4", "PEND5"]
    assert result["ready_items"] == []
    assert all(item["actionability_status"] == "Breakout Trigger Pending" for item in result["display_items"])


def test_hard_excluded_candidates_do_not_display():
    rows = [
        _sp500(ticker="BLOCK", signal="DATA_BLOCKED"),
        _sp500(ticker="AVOID", signal="AVOID"),
        _sp500(ticker="READY1"),
    ]
    result = apply_ready_gate(rows, section="sp500_ready_setup", target_count=5)
    assert [item["ticker"] for item in result["display_items"]] == ["READY1"]
    assert {item["ticker"] for item in result["hard_excluded_items"]} == {"BLOCK", "AVOID"}


def test_attachment_disabled_manifest_copy_does_not_list_skipped_rows():
    manifest = {
        "attachments_enabled": False,
        "attachments": [{"filename": "Qavorel_Report.html", "attached": False, "skipped_reason": "attachments_disabled"}],
    }
    html = render_manifest_attachment_html(manifest)
    text = render_manifest_attachment_text(manifest)
    assert "Reports: attachments disabled for this run." in html
    assert "Reports: attachments disabled for this run." in text
    assert "skipped" not in html.lower()
    assert "skipped" not in text.lower()
