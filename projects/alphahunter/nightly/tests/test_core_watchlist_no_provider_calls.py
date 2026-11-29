from projects.alphahunter.nightly.core_watchlist.core_watchlist_integration import run_core_watchlist
from core_watchlist_test_helpers import make_core_config


def test_core_watchlist_no_provider_calls(tmp_path, monkeypatch):
    fixture = make_core_config(tmp_path)
    monkeypatch.setattr("urllib.request.urlopen", lambda *a, **k: (_ for _ in ()).throw(AssertionError("provider called")))
    result = run_core_watchlist(fixture["config_path"])
    assert result["summary"]["provider_calls_made"] == 0
    assert result["summary"]["fmp_calls_made"] == 0
