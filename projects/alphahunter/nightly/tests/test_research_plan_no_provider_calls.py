from projects.alphahunter.nightly.research_plans.research_plan_builder import build_research_plans

from research_plan_test_helpers import write_minimal_inputs


def test_research_plans_do_not_import_or_call_provider_clients(tmp_path, monkeypatch):
    cfg = write_minimal_inputs(tmp_path)
    payload = build_research_plans(cfg)
    assert payload["provider_calls_made"] == 0
    assert payload["fmp_calls_made"] == 0
    assert payload["local_only_mode"] is True
    assert cfg["input_files"]["provider_cache_dir"]
