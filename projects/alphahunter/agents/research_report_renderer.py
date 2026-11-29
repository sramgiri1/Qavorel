"""Markdown rendering for AlphaHunter agent outputs."""

from __future__ import annotations

from typing import Any


def render_candidate_slate(slate: dict[str, Any]) -> str:
    rows = [
        f"| {candidate['ticker']} | {candidate['alpha_score']} | {candidate['confidence']} | {candidate['selection_reason']} |"
        for candidate in slate.get("candidates", [])
    ] or ["| None | 0 | 0 | None |"]
    return "\n".join([
        "# Candidate Slate",
        "",
        "| Ticker | Alpha Score | Confidence | Reason |",
        "| --- | --- | --- | --- |",
        *rows,
        "",
    ])


def render_analyst_memo(memo: dict[str, Any]) -> str:
    return "\n".join([
        f"# Analyst Memo: {memo['ticker']}",
        "",
        memo["setup_summary"],
        "",
        "## Positive Evidence",
        *[f"- {item}" for item in memo.get("positive_evidence_summary", [])],
        "",
        "## Risks Acknowledged",
        *[f"- {item}" for item in memo.get("risks_acknowledged", [])],
        "",
    ])


def render_investigator_memo(memo: dict[str, Any]) -> str:
    return "\n".join([
        f"# Investigator Memo: {memo['ticker']}",
        "",
        memo["bear_case_summary"],
        "",
        "## Risk Evidence",
        *[f"- {item}" for item in memo.get("risk_evidence_summary", [])],
        "",
        "## Missing Data",
        *[f"- {item}" for item in memo.get("missing_data_warnings", [])],
        "",
    ])


def render_auditor_report(report: dict[str, Any]) -> str:
    return "\n".join([
        f"# Auditor Report: {report['ticker']}",
        "",
        f"- Status: {report['status']}",
        f"- Human review recommendation: {report['human_review_recommendation']}",
        "",
        "## Warnings",
        *[f"- {item}" for item in report.get("warnings", []) or ["None"]],
        "",
        "## Errors",
        *[f"- {item}" for item in report.get("errors", []) or ["None"]],
        "",
    ])


def render_oracle_report(report: dict[str, Any]) -> str:
    return "\n".join([
        f"# Research Report: {report['ticker']}",
        "",
        f"- Alpha Score: {report['alpha_score']}",
        f"- Confidence: {report['confidence']}",
        f"- Human review status: {report['human_review_status']}",
        "",
        "## Setup Summary",
        report["setup_summary"],
        "",
        "## Positive Case",
        *[f"- {item}" for item in report.get("positive_case", [])],
        "",
        "## Negative Case",
        *[f"- {item}" for item in report.get("negative_case", [])],
        "",
        "## Key Risks",
        *[f"- {item}" for item in report.get("key_risks", [])],
        "",
        "## Missing Data",
        *[f"- {item}" for item in _format_missing(report.get("missing_data", []))],
        "",
        "## Backtest Context",
        str(report.get("backtest_context", {})),
        "",
        f"Disclaimer: {report['disclaimer']}",
        "",
    ])


def render_digest(digest: dict[str, Any]) -> str:
    return "\n".join([
        f"# {digest['digest_type'].title()} Research Digest",
        "",
        f"- Candidates: {digest['candidate_count']}",
        "",
        "## Top Candidates",
        *[f"- {item['ticker']}: {item['alpha_score']}" for item in digest.get("top_candidates", [])],
        "",
        "## Review Queue",
        str(digest.get("review_queue_summary", {})),
        "",
        f"Disclaimer: {digest['disclaimer']}",
        "",
    ])


def _format_missing(items: list[dict[str, Any]]) -> list[str]:
    return [f"{item.get('field')}: {item.get('reason')}" for item in items] or ["None recorded."]
