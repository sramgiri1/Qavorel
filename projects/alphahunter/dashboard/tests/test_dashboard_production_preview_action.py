from __future__ import annotations

from projects.alphahunter.dashboard.dashboard_action_preflight import preflight_dashboard_action
from projects.alphahunter.dashboard.dashboard_action_runner import build_dashboard_command


def test_production_preview_requires_confirmation_phrase() -> None:
    preflight = preflight_dashboard_action("production_preview", {"confirmation_phrase": "wrong"})
    assert preflight.status == "blocked"
    assert "PREVIEW PRODUCTION 1 ORDER" in preflight.errors[0]


def test_production_preview_command_never_contains_place_flag() -> None:
    preflight = preflight_dashboard_action("production_preview", {"confirmation_phrase": "PREVIEW PRODUCTION 1 ORDER"})
    assert preflight.ok
    spec = build_dashboard_command("production_preview", preflight.normalized_payload)
    joined = " ".join(spec.args)
    assert "--confirm-production-preview" in spec.args
    assert "place" not in joined.lower()
