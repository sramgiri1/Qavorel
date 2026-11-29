from projects.alphahunter.nightly.core_watchlist.core_watchlist_builder import build_core_watchlist
from core_watchlist_test_helpers import make_core_config


def test_core_watchlist_builder_does_not_call_providers_by_default(tmp_path, monkeypatch):
    fixture = make_core_config(tmp_path)
    monkeypatch.setattr("urllib.request.urlopen", lambda *a, **k: (_ for _ in ()).throw(AssertionError("provider called")))
    payload = build_core_watchlist(fixture["config"])
    assert payload["summary"]["selected_count"] == fixture["config"]["target_count"]
    assert payload["provider_calls_made"] == 0
