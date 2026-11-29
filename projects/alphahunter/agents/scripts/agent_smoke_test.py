"""Smoke test for AlphaHunter deterministic research agents."""

from __future__ import annotations

import json
import socket
import sys
from pathlib import Path
from unittest.mock import patch

AGENTS_DIR = Path(__file__).resolve().parents[1]
if str(AGENTS_DIR) not in sys.path:
    sys.path.insert(0, str(AGENTS_DIR))

from agent_io import DEFAULT_AGENT_CONFIG_PATH
from agent_runner import run_research_agents
from claim_checker import check_claims
from report_safety import banned_language_hits


def main() -> int:
    with patch.object(socket, "socket", side_effect=AssertionError("network call attempted")):
        result = run_research_agents(config_path=DEFAULT_AGENT_CONFIG_PATH, generated_at="2026-05-30T19:00:00Z")
    output_paths = result.output_paths
    report_files = list((Path(output_paths["summary"]).parents[0] / "reports").glob("*_research_report.json"))
    memo_files = list((Path(output_paths["summary"]).parents[0] / "memos").glob("*_analyst_memo.json"))
    investigator_files = list((Path(output_paths["summary"]).parents[0] / "memos").glob("*_investigator_memo.json"))
    audit_files = list((Path(output_paths["summary"]).parents[0] / "audits").glob("*_audit_report.json"))
    review_queue = json.loads(Path(output_paths["review_queue"]).read_text(encoding="utf-8"))
    text = json.dumps(result.to_dict())
    checks = {
        "candidate slate created": Path(output_paths["candidate_slate_json"]).exists(),
        "analyst memo created": bool(memo_files),
        "investigator memo created": bool(investigator_files),
        "auditor report created": bool(audit_files),
        "oracle report created": bool(report_files),
        "relay digest created": Path(output_paths["daily_digest_json"]).exists(),
        "review queue created": bool(review_queue),
        "audit file created": bool(result.audit_path and Path(result.audit_path).exists()),
        "claims have citations": _claims_have_citations(report_files),
        "no recommendation language": not banned_language_hits(text),
        "no failures": result.reports_failed == 0,
    }
    print("AlphaHunter Agent Smoke Test")
    for name, passed in checks.items():
        print(f"{'PASS' if passed else 'FAIL'} - {name}")
    return 0 if all(checks.values()) else 1


def _claims_have_citations(report_files: list[Path]) -> bool:
    for path in report_files:
        report = json.loads(path.read_text(encoding="utf-8"))
        for claim in report.get("claims", []):
            if not claim.get("evidence_ids") and not claim.get("source_paths"):
                return False
    return bool(report_files)


if __name__ == "__main__":
    raise SystemExit(main())
