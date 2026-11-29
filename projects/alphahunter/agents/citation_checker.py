"""Citation validation for AlphaHunter agent outputs."""

from __future__ import annotations

from typing import Any


def evidence_ids_from_package(package: dict[str, Any]) -> set[str]:
    ids = set()
    for section in ["positive_evidence", "negative_evidence", "neutral_evidence"]:
        ids.update(item.get("evidence_id") for item in package.get(section, []) if item.get("evidence_id"))
    return ids


def check_citations(citations: list[dict[str, Any]], evidence_package: dict[str, Any], score: dict[str, Any], signals: list[dict[str, Any]], backtest_result: dict[str, Any]) -> dict[str, Any]:
    valid_evidence = evidence_ids_from_package(evidence_package)
    valid_signals = {signal.get("id") for signal in signals if signal.get("id")}
    score_id = score.get("id")
    errors = []
    seen = set()
    deduped = []
    for citation in citations:
        key = tuple(sorted((k, str(v)) for k, v in citation.items() if v is not None))
        if key not in seen:
            seen.add(key)
            deduped.append(citation)
        if citation.get("evidence_id") and citation["evidence_id"] not in valid_evidence:
            errors.append(f"missing evidence id: {citation['evidence_id']}")
        if citation.get("signal_id") and citation["signal_id"] not in valid_signals:
            errors.append(f"missing signal id: {citation['signal_id']}")
        if citation.get("score_id") and citation["score_id"] != score_id:
            errors.append(f"missing score id: {citation['score_id']}")
        if citation.get("backtest_result_id") and not backtest_result:
            errors.append("missing backtest result")
    coverage = 1.0 if citations and not errors else 0.0 if errors else 0.5
    return {"passed": not errors, "errors": errors, "deduped_citations": deduped, "citation_coverage_score": coverage}
