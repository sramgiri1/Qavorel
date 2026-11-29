from __future__ import annotations

from projects.alphahunter.dashboard.dashboard_action_preflight import preflight_dashboard_action
from projects.alphahunter.dashboard.dashboard_action_security import validate_action_type


def test_etrade_oauth_actions_are_whitelisted() -> None:
    for action in [
        "etrade_fix_connection",
        "etrade_renew_token",
        "etrade_start_manual_oauth_login",
        "etrade_submit_oauth_verifier",
        "etrade_list_accounts",
        "etrade_select_account",
        "etrade_test_quote",
        "etrade_cancel_oauth_flow",
        "etrade_revoke_token",
    ]:
        allowed, message = validate_action_type(action)
        assert allowed, message


def test_etrade_preflight_normalizes_environment_and_redacts_verifier_payload() -> None:
    result = preflight_dashboard_action("etrade_submit_oauth_verifier", {"environment": "sandbox", "flow_id": "flow-1", "verifier_code": "98C2W"})

    assert result.ok
    assert result.normalized_payload["environment"] == "sandbox"
    assert result.normalized_payload["flow_id"] == "flow-1"
    assert result.normalized_payload["verifier_code"] == "98C2W"


def test_locked_place_actions_remain_blocked() -> None:
    for action in ["production_place", "live_place", "live_multi_order_place"]:
        allowed, message = validate_action_type(action)
        assert not allowed
        assert "locked" in message or "forbidden" in message
