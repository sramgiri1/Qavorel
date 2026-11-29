"""Human review queue handling for AlphaHunter research outputs."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from agent_io import DEFAULT_OUTPUT_DIR, write_json
from agent_types import HumanReviewRecord


def determine_human_review(context: dict[str, Any], audit_report: dict[str, Any] | None = None, rules: dict[str, Any] | None = None) -> tuple[str, list[str]]:
    rules = rules or {}
    reasons = []
    if rules.get("required_when", {}).get("oracle_report_generated", True):
        reasons.append("Oracle report generated")
    score = context.get("score", {})
    if score.get("total_score", 0) > rules.get("required_when", {}).get("alpha_score_above", 85):
        reasons.append("Alpha Score above review threshold")
    if score.get("confidence", 1) < rules.get("required_when", {}).get("confidence_below", 0.65):
        reasons.append("Confidence below review threshold")
    if context.get("evidence_package", {}).get("audit_status") != "passed":
        reasons.append("Evidence package audit status is not passed")
    if audit_report and audit_report.get("status") != "passed":
        reasons.append("Auditor did not pass report")
    if context.get("risk_penalty", 0) < rules.get("required_when", {}).get("risk_penalty_worse_than", -15):
        reasons.append("Risk penalty beyond review threshold")
    return ("required" if reasons else "not_required"), reasons


def create_review_record(ticker: str, generated_at: str, reasons: list[str], linked_report_path: str, linked_audit_path: str) -> dict[str, Any]:
    return HumanReviewRecord(
        review_id=f"review_{ticker}_{generated_at.replace(':', '').replace('-', '')}",
        ticker=ticker,
        created_at=generated_at,
        status="required" if reasons else "not_required",
        reasons=reasons,
        linked_report_path=linked_report_path,
        linked_audit_path=linked_audit_path,
    ).to_dict()


def write_review_item(record: dict[str, Any], output_dir: str | Path = DEFAULT_OUTPUT_DIR) -> Path:
    return write_json(Path(output_dir) / "review_queue" / f"{record['ticker']}_review_item.json", record)
