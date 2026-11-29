"""Safety checks for AlphaHunter agent reports."""

from __future__ import annotations

from typing import Any

from agent_io import load_banned_language

REQUIRED_ORACLE_DISCLAIMER = (
    "This report is for research purposes only and is not investment advice. "
    "It does not recommend buying, selling, or holding any security. "
    "Backtest results are hypothetical and do not guarantee future performance."
)


def _strip_allowed_disclosures(text: str, banned_config: dict[str, Any]) -> str:
    cleaned = text
    for disclosure in banned_config.get("allowed_disclosures", []):
        cleaned = cleaned.replace(disclosure, "")
    return cleaned


def banned_language_hits(text: str, banned_config: dict[str, Any] | None = None) -> list[str]:
    config = banned_config or load_banned_language()
    lowered = _strip_allowed_disclosures(text, config).lower()
    return sorted({term for term in config.get("banned_terms", []) if term.lower() in lowered})


def check_report_safety(report: dict[str, Any] | str, *, require_disclaimer: bool = True) -> dict[str, Any]:
    text = report if isinstance(report, str) else str(report)
    hits = banned_language_hits(text)
    errors = []
    if hits:
        errors.append(f"banned language detected: {hits}")
    if require_disclaimer and REQUIRED_ORACLE_DISCLAIMER not in text:
        errors.append("required disclaimer missing")
    if isinstance(report, dict):
        if not report.get("key_risks") and not report.get("risk_evidence_summary"):
            errors.append("risk section missing")
        if "missing_data" not in report and "missing_data_warnings" not in report:
            errors.append("missing-data section missing")
        if "backtest" not in text.lower():
            errors.append("backtest caveat missing")
        if not report.get("human_review_status"):
            errors.append("human review status missing")
    return {"passed": not errors, "hits": hits, "errors": errors}
