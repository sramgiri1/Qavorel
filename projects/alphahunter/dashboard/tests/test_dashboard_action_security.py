from __future__ import annotations

import pytest

from projects.alphahunter.dashboard import dashboard_action_security as security
from projects.alphahunter.dashboard.dashboard_action_security import (
    bounded_int,
    get_or_create_persisted_action_token,
    read_persisted_action_token,
    sanitize_ticker,
    validate_action_token,
    write_persisted_action_token,
)


def test_token_validation_requires_exact_session_token() -> None:
    assert validate_action_token("abc", "abc") is True
    assert validate_action_token("abc", "abcd") is False
    assert validate_action_token("", "abc") is False


def test_dashboard_action_token_persists_for_regenerated_dashboard(tmp_path, monkeypatch) -> None:
    token_path = tmp_path / "latest_dashboard_action_session.json"
    monkeypatch.setattr(security, "DASHBOARD_ACTION_SESSION_JSON", token_path)

    assert read_persisted_action_token() == ""
    assert write_persisted_action_token("TOKEN-A") == "TOKEN-A"
    assert read_persisted_action_token() == "TOKEN-A"
    assert get_or_create_persisted_action_token() == "TOKEN-A"


def test_ticker_sanitizer_rejects_unsafe_values() -> None:
    assert sanitize_ticker("crdo") == "CRDO"
    with pytest.raises(ValueError):
        sanitize_ticker("CRDO; rm -rf /")


def test_bounded_int_rejects_out_of_range() -> None:
    assert bounded_int("10", default=5, minimum=1, maximum=25) == 10
    with pytest.raises(ValueError):
        bounded_int("1000", default=5, minimum=1, maximum=25)
