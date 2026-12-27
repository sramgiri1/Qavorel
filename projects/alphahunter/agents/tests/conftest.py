"""Materialize agent fixture inputs so tests do not depend on generated output/ files."""

from __future__ import annotations

import json
import sys
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
AGENTS_DIR = TESTS_DIR.parent
REPO_ROOT = AGENTS_DIR.parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(AGENTS_DIR) not in sys.path:
    sys.path.insert(0, str(AGENTS_DIR))
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))


def _write(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def pytest_configure() -> None:
    fixtures = AGENTS_DIR / "fixtures"
    scores = json.loads((fixtures / "mock_agent_input_scores.json").read_text(encoding="utf-8"))
    signals = json.loads((fixtures / "mock_agent_input_signals.json").read_text(encoding="utf-8"))
    evidence = json.loads((fixtures / "mock_agent_input_evidence_package.json").read_text(encoding="utf-8"))
    backtest = json.loads((fixtures / "mock_agent_input_backtest_summary.json").read_text(encoding="utf-8"))
    ticker = str(evidence.get("ticker") or (scores[0].get("ticker") if isinstance(scores, list) and scores else "TEST"))
    package_dir = REPO_ROOT / "projects/alphahunter/output/evidence/packages"
    package_path = package_dir / f"{ticker}_evidence.json"
    _write(REPO_ROOT / "projects/alphahunter/output/scores/latest_scores.json", scores)
    _write(REPO_ROOT / "projects/alphahunter/output/scores/top_50.json", scores[:50] if isinstance(scores, list) else scores)
    _write(REPO_ROOT / "projects/alphahunter/output/signals/latest_signals.json", signals)
    _write(
        REPO_ROOT / "projects/alphahunter/output/evidence/latest_evidence_index.json",
        {"packages": [{"ticker": ticker, "json_path": str(package_path)}]},
    )
    _write(package_path, evidence)
    _write(REPO_ROOT / "projects/alphahunter/output/backtests/latest_backtest_summary.json", backtest)
    _write(REPO_ROOT / "projects/alphahunter/output/backtests/latest_backtest_result.json", backtest)
