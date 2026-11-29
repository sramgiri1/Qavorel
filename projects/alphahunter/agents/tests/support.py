import json
import sys
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
AGENTS_DIR = TESTS_DIR.parent
ALPHAHUNTER_DIR = AGENTS_DIR.parent
REPO_ROOT = ALPHAHUNTER_DIR.parents[1]
GENERATED_AT = "2026-05-30T19:00:00Z"

if str(AGENTS_DIR) not in sys.path:
    sys.path.insert(0, str(AGENTS_DIR))


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def fixture(name: str):
    return read_json(AGENTS_DIR / "fixtures" / name)


def config():
    return read_json(AGENTS_DIR / "config" / "agent_config.example.json")


def banned_language_config():
    return read_json(AGENTS_DIR / "config" / "banned_language.json")


def human_review_rules():
    return read_json(AGENTS_DIR / "config" / "human_review_rules.json")


def workflow(name: str):
    return read_json(AGENTS_DIR / "workflows" / name)


def output_research_dir():
    return ALPHAHUNTER_DIR / "output" / "research"


def default_score():
    return fixture("mock_agent_input_scores.json")[0]


def default_signals():
    return fixture("mock_agent_input_signals.json")


def default_evidence_package():
    return fixture("mock_agent_input_evidence_package.json")


def default_backtest_summary():
    return fixture("mock_agent_input_backtest_summary.json")

