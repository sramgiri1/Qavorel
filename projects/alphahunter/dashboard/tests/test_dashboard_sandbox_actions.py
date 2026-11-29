from __future__ import annotations

from datetime import datetime, timedelta, timezone

from projects.alphahunter.dashboard.dashboard_action_preflight import preflight_dashboard_action
from projects.alphahunter.dashboard.dashboard_action_runner import DashboardActionRunnerConfig, run_dashboard_action
from projects.alphahunter.dashboard.dashboard_action_store import read_preview_manifest, write_preview_manifest
from projects.alphahunter.dashboard.dashboard_action_types import DashboardActionRequest


def test_sandbox_preview_creates_preview_manifest_in_dry_run() -> None:
    result = run_dashboard_action(
        DashboardActionRequest(action_type="sandbox_preview", payload={"target_orders": 5, "quantity": 10}, action_id="test-sandbox-preview"),
        config=DashboardActionRunnerConfig(dry_run=True, auto_refresh_after_action=False),
    )

    manifest = read_preview_manifest(result.preview_manifest_id)
    assert result.status == "completed"
    assert result.broker_preview_called is False
    assert result.broker_place_called is False
    assert manifest["execution_mode"] == "sandbox_preview"
    assert manifest["production_endpoint_used"] is False
    assert manifest["live_orders_placed"] == 0


def test_sandbox_place_requires_preview_manifest() -> None:
    preflight = preflight_dashboard_action("sandbox_place_from_preview", {"dashboard_preview_id": "missing", "confirmation_phrase": "PLACE SANDBOX 5 ORDERS"})
    assert preflight.status == "blocked"
    assert "manifest" in preflight.errors[0]


def test_sandbox_place_rejects_expired_preview_manifest() -> None:
    write_preview_manifest(
        {
            "dashboard_preview_id": "expired-preview",
            "action_id": "A",
            "generated_at": "2026-06-05T00:00:00Z",
            "expires_at": (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat().replace("+00:00", "Z"),
            "execution_mode": "sandbox_preview",
            "target_order_count": 1,
            "tickets_previewed": 1,
            "ticket_hash": "h",
            "ticket_symbols": ["CRDO"],
            "quantities": {"CRDO": 10},
            "limit_prices": {"CRDO": 100.0},
            "place_bridge_available": True,
        }
    )
    preflight = preflight_dashboard_action("sandbox_place_from_preview", {"dashboard_preview_id": "expired-preview", "confirmation_phrase": "PLACE SANDBOX 1 ORDERS"})
    assert preflight.status == "blocked"
    assert "expired" in preflight.errors[0].lower()


def test_sandbox_place_blocks_when_safe_bridge_missing() -> None:
    expires = (datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat().replace("+00:00", "Z")
    write_preview_manifest(
        {
            "dashboard_preview_id": "bridge-missing",
            "action_id": "A",
            "generated_at": "2026-06-05T00:00:00Z",
            "expires_at": expires,
            "execution_mode": "sandbox_preview",
            "target_order_count": 1,
            "tickets_previewed": 1,
            "ticket_hash": "h",
            "ticket_symbols": ["CRDO"],
            "quantities": {"CRDO": 10},
            "limit_prices": {"CRDO": 100.0},
            "place_bridge_available": False,
        }
    )
    preflight = preflight_dashboard_action("sandbox_place_from_preview", {"dashboard_preview_id": "bridge-missing", "confirmation_phrase": "PLACE SANDBOX 1 ORDERS"})
    assert preflight.status == "blocked"
    assert "bridge" in preflight.errors[0].lower()
