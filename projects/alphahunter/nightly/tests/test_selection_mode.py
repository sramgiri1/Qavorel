from projects.alphahunter.nightly.selection.selection_mode import normalize_selection_mode, selection_mode_for_provider_mode


def test_provider_live_defaults_to_live_first():
    assert selection_mode_for_provider_mode("live") == "live-first"
    assert normalize_selection_mode(None, provider_mode="live") == "live-first"


def test_cache_and_latest_modes_resolve_without_live_requirement():
    assert selection_mode_for_provider_mode("cache-first") == "cache-first"
    assert selection_mode_for_provider_mode("cache-only") == "cache-first"
    assert selection_mode_for_provider_mode("local-outputs-only") == "latest-only"
    assert normalize_selection_mode("latest-only", provider_mode="live") == "latest-only"
