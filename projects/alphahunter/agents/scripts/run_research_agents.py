"""CLI for running AlphaHunter deterministic research agents."""

from __future__ import annotations

import sys
from pathlib import Path

AGENTS_DIR = Path(__file__).resolve().parents[1]
if str(AGENTS_DIR) not in sys.path:
    sys.path.insert(0, str(AGENTS_DIR))

from agent_io import DEFAULT_AGENT_CONFIG_PATH
from agent_runner import run_research_agents


def main() -> int:
    config_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_AGENT_CONFIG_PATH
    result = run_research_agents(config_path=config_path)
    print("AlphaHunter Research Agents")
    print(f"Generated at: {result.generated_at}")
    print(f"Candidates selected: {result.candidates_selected}")
    print(f"Reports generated: {result.reports_generated}")
    print(f"Review items: {result.human_review_items_created}")
    print(f"Audit path: {result.audit_path}")
    return 0 if result.reports_failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
