from projects.alphahunter.nightly.research_plans.research_plan_config import load_research_plan_config, research_plans_enabled


def test_research_plan_config_loads():
    cfg = load_research_plan_config()
    assert cfg["mode"] == "local_outputs_only"
    assert cfg["provider_calls_allowed"] is False
    assert research_plans_enabled({"use_research_plans": True}, cfg)

