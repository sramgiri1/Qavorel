from pathlib import Path

from projects.alphahunter.nightly.research_plans.research_plan_builder import build_research_plans
from projects.alphahunter.nightly.research_plans.research_plan_renderer import write_research_plan_outputs

from research_plan_test_helpers import write_minimal_inputs


def test_research_plan_renderer_writes_json_and_markdown(tmp_path):
    cfg = write_minimal_inputs(tmp_path)
    payload = build_research_plans(cfg)
    paths = write_research_plan_outputs(payload, cfg)
    assert Path(paths["research_plans_json"]).exists()
    assert Path(paths["research_plans_md"]).exists()
    assert Path(paths["research_plan_validation_json"]).exists()
    assert Path(paths["research_plan_validation_md"]).exists()
    assert Path(paths["research_plan_quality_json"]).exists()
    assert Path(paths["research_plan_quality_md"]).exists()
    assert "Research Plan Summary" in Path(paths["research_plans_md"]).read_text()
    assert "Quick Reference" in Path(paths["research_plans_md"]).read_text()
    assert "Plan Status" in Path(paths["research_plans_md"]).read_text()
