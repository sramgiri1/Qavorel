"""Contract helpers for AlphaHunter research agents."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from agent_io import AGENTS_DIR
from agent_types import AgentInputContract, AgentOutputContract, utc_now


CONTRACTS_DIR = AGENTS_DIR / "contracts"


def load_contract_schema(name: str) -> dict[str, Any]:
    with (CONTRACTS_DIR / name).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def validate_required_fields(payload: dict[str, Any], schema_name: str) -> list[str]:
    schema = load_contract_schema(schema_name)
    return [field for field in schema.get("required", []) if field not in payload]


def make_input_contract(agent_name: str, task_id: str, input_paths: list[str]) -> dict[str, Any]:
    return AgentInputContract(
        contract_id=f"{agent_name}_{task_id}_input",
        schema_version="1.0.0",
        agent_name=agent_name,
        task_id=task_id,
        created_at=utc_now(),
        input_paths=input_paths,
        required_inputs=input_paths,
        optional_inputs=[],
        allowed_sources=["phase4_signals", "phase5_scores", "phase6_evidence", "phase10_backtests", "alphahunter_policy"],
        forbidden_actions=["live_data_fetch", "trade_execution", "unsupported_claims"],
        guardrails=["cite_material_claims", "block_recommendation_language", "require_human_review"],
        human_review_policy={"default_oracle_status": "required"},
    ).to_dict()


def make_output_contract(
    *,
    agent_name: str,
    task_id: str,
    status: str,
    generated_at: str,
    inputs_used: list[str],
    claims: list[dict[str, Any]],
    citations: list[dict[str, Any]],
    evidence_ids: list[str],
    source_paths: list[str],
    confidence: float,
    warnings: list[str] | None = None,
    errors: list[str] | None = None,
    banned_language_check: dict[str, Any] | None = None,
    human_review_status: str = "required",
) -> dict[str, Any]:
    return AgentOutputContract(
        contract_id=f"{agent_name}_{task_id}_output",
        schema_version="1.0.0",
        agent_name=agent_name,
        task_id=task_id,
        status=status,
        generated_at=generated_at,
        inputs_used=inputs_used,
        claims=claims,
        citations=citations,
        evidence_ids=evidence_ids,
        source_paths=source_paths,
        confidence=confidence,
        data_quality={"quality_status": "valid" if status == "passed" else "partial"},
        warnings=warnings or [],
        errors=errors or [],
        banned_language_check=banned_language_check or {"passed": True, "hits": []},
        human_review_status=human_review_status,
    ).to_dict()
