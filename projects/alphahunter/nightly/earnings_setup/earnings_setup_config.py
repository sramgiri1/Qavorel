"""Config defaults for earnings-calendar setup integration."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from projects.alphahunter.nightly.research_plans.research_plan_config import load_research_plan_config


DEFAULT_OUTPUT_DIR = Path("projects/alphahunter/output/data/earnings_calendar/earnings_setup")


def load_earnings_setup_config(config_path: str | Path | None = None) -> dict[str, Any]:
    config = load_research_plan_config(config_path)
    config.setdefault("earnings_setup", {})
    config["earnings_setup"].setdefault("output_dir", str(DEFAULT_OUTPUT_DIR))
    config["earnings_setup"].setdefault("require_full_engine_for_sandbox", True)
    config["earnings_setup"].setdefault("allow_lightweight_fallback_for_email", True)
    return config
