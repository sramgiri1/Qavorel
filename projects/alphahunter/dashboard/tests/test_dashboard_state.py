from __future__ import annotations

from pathlib import Path

from projects.alphahunter.automation.smart_profiles.profile_registry import profile_names
from projects.alphahunter.dashboard.dashboard_config import CSS_PATH, JS_PATH, MOCK_DATA_PATH, TEMPLATE_PATH
from projects.alphahunter.dashboard.dashboard_state_builder import build_mock_dashboard_state


def test_dashboard_source_files_exist() -> None:
    required = [
        Path("projects/alphahunter/dashboard/__init__.py"),
        Path("projects/alphahunter/dashboard/qavorel_dashboard.py"),
        Path("projects/alphahunter/dashboard/dashboard_types.py"),
        Path("projects/alphahunter/dashboard/dashboard_config.py"),
        Path("projects/alphahunter/dashboard/dashboard_artifact_loader.py"),
        Path("projects/alphahunter/dashboard/dashboard_state_builder.py"),
        Path("projects/alphahunter/dashboard/dashboard_renderer.py"),
        Path("projects/alphahunter/dashboard/dashboard_quality.py"),
        Path("projects/alphahunter/dashboard/dashboard_mockup_generator.py"),
        TEMPLATE_PATH,
        CSS_PATH,
        JS_PATH,
        MOCK_DATA_PATH,
        Path("projects/alphahunter/dashboard/ui/docs/qavorel_dashboard_stack_decision.md"),
        Path("projects/alphahunter/dashboard/ui/docs/qavorel_dashboard_review_checklist.md"),
    ]
    missing = [str(path) for path in required if not path.exists()]
    assert not missing


def test_mock_data_validates_and_preserves_dashboard_contract() -> None:
    state = build_mock_dashboard_state()
    payload = state.to_dict()

    assert payload["dashboard_mode"] == "mock_data"
    assert payload["environment"] == "sandbox"
    assert payload["live_trading_status"] == "locked"
    assert payload["production_place_enabled"] is False
    assert payload["sandbox_enabled"] is True
    assert payload["executionFill"]
    assert payload["providers"]
    assert payload["actionLog"]

    action_types = {action["action_type"] for action in payload["actions"]}
    assert "production_place" not in action_types
    assert "live_place_locked" in action_types

    locked_action = next(action for action in payload["actions"] if action["action_type"] == "live_place_locked")
    assert locked_action["forbidden_in_this_phase"] is True
    assert locked_action["enabled_in_mockup"] is False

    sandbox_place = next(action for action in payload["actions"] if action["action_type"] == "sandbox_place")
    assert sandbox_place["confirmation_required"] is True
    assert sandbox_place["enabled_in_mockup"] is False


def test_existing_smart_profiles_are_unaffected() -> None:
    names = set(profile_names())
    assert "research-5" in names
    assert "sandbox-preview-5" in names
    assert "sandbox-5" in names
    assert "earnings-tomorrow" in names
    assert "portfolio" in names
    assert "prod-preview-1" in names
    assert "live-canary-1" in names
    assert "live-5" in names
