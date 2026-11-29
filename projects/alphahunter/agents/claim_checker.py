"""Claim validation for AlphaHunter agent outputs."""

from __future__ import annotations

from typing import Any

from citation_checker import evidence_ids_from_package


def check_claims(claims: list[dict[str, Any]], evidence_package: dict[str, Any]) -> dict[str, Any]:
    valid_evidence = evidence_ids_from_package(evidence_package)
    errors = []
    supported = 0
    unsupported = 0
    for claim in claims:
        evidence_ids = set(claim.get("evidence_ids", []))
        source_paths = claim.get("source_paths", [])
        if not evidence_ids and not source_paths:
            errors.append(f"{claim.get('claim_id')}: missing citation")
            unsupported += 1
            claim["supported"] = False
            claim["support_status"] = "missing_evidence"
            continue
        missing = [evidence_id for evidence_id in evidence_ids if evidence_id not in valid_evidence]
        if missing:
            errors.append(f"{claim.get('claim_id')}: unknown evidence ids {missing}")
            unsupported += 1
            claim["supported"] = False
            claim["support_status"] = "unsupported"
            continue
        if "numeric_value" in claim and "source_value" in claim and abs(float(claim["numeric_value"]) - float(claim["source_value"])) > 0.0001:
            errors.append(f"{claim.get('claim_id')}: numeric mismatch")
            unsupported += 1
            claim["supported"] = False
            claim["support_status"] = "contradicted"
            continue
        supported += 1
        claim["supported"] = True
        claim["support_status"] = "supported"
    return {"passed": not errors, "errors": errors, "supported_claims": supported, "unsupported_claims": unsupported}
