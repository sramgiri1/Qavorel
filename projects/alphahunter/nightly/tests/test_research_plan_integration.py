from pathlib import Path

from projects.alphahunter.nightly.research_plans.research_plan_integration import run_research_plans

from research_plan_test_helpers import write_json, write_minimal_inputs


def test_research_plan_integration_runs_local_only(tmp_path):
    cfg = write_minimal_inputs(tmp_path)
    cfg_path = write_json(tmp_path / "research_plan_config.json", cfg)
    result = run_research_plans(cfg_path)
    assert result["summary"]["provider_calls_made"] == 0
    assert Path(result["output_paths"]["research_plans_md"]).exists()

