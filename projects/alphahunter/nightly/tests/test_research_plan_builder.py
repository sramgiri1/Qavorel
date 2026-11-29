from projects.alphahunter.nightly.research_plans.research_plan_builder import build_research_plans

from research_plan_test_helpers import write_minimal_inputs


def test_research_plan_builder_creates_buy_watch_and_skips_data_blocked(tmp_path):
    cfg = write_minimal_inputs(tmp_path, "ABC", "BUY")
    payload = build_research_plans(cfg)
    assert payload["summary"]["plans_generated"] == 1
    assert payload["cards"][0]["target_2"] is not None
    cfg = write_minimal_inputs(tmp_path, "XYZ", "DATA_BLOCKED")
    payload = build_research_plans(cfg)
    assert payload["cards"][0]["plan_status"] == "data_blocked"

