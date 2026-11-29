"""Dataclasses for AlphaHunter research agents."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


@dataclass
class AgentRunContext:
    generated_at: str
    config: dict[str, Any]
    output_dir: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AgentInputContract:
    contract_id: str
    schema_version: str
    agent_name: str
    task_id: str
    created_at: str
    input_paths: list[str]
    required_inputs: list[str]
    optional_inputs: list[str]
    allowed_sources: list[str]
    forbidden_actions: list[str]
    guardrails: list[str]
    human_review_policy: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AgentClaim:
    claim_id: str
    claim_text: str
    claim_type: str
    evidence_ids: list[str]
    source_paths: list[str]
    confidence: float
    data_quality: dict[str, Any]
    supported: bool = True
    support_status: str = "supported"
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AgentCitation:
    citation_id: str
    citation_type: str
    source_path: str
    evidence_id: str | None = None
    signal_id: str | None = None
    score_id: str | None = None
    backtest_result_id: str | None = None
    source_reference: dict[str, Any] | None = None
    quote_or_value: Any = None
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AgentOutputContract:
    contract_id: str
    schema_version: str
    agent_name: str
    task_id: str
    status: str
    generated_at: str
    inputs_used: list[str]
    claims: list[dict[str, Any]]
    citations: list[dict[str, Any]]
    evidence_ids: list[str]
    source_paths: list[str]
    confidence: float
    data_quality: dict[str, Any]
    warnings: list[str]
    errors: list[str]
    banned_language_check: dict[str, Any]
    human_review_status: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CandidateRecord:
    ticker: str
    company_id: str
    company_name: str
    alpha_score: float
    confidence: float
    evidence_package_id: str
    evidence_package_path: str
    main_positive_signals: list[str]
    main_negative_signals: list[str]
    risk_penalty: float
    missing_data_summary: list[dict[str, Any]]
    backtest_context: dict[str, Any]
    selection_reason: str
    human_review_required: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CandidateSlate:
    generated_at: str
    candidates: list[dict[str, Any]]
    claims: list[dict[str, Any]]
    citations: list[dict[str, Any]]
    warnings: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AnalystMemo:
    ticker: str
    generated_at: str
    memo_version: str
    setup_summary: str
    positive_evidence_summary: list[str]
    key_watch_items: list[str]
    risks_acknowledged: list[str]
    claims: list[dict[str, Any]]
    citations: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class InvestigatorMemo:
    ticker: str
    generated_at: str
    memo_version: str
    bear_case_summary: str
    risk_evidence_summary: list[str]
    missing_data_warnings: list[str]
    confidence_concerns: list[str]
    claims: list[dict[str, Any]]
    citations: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AuditorReport:
    ticker: str
    generated_at: str
    status: str
    claim_validation: dict[str, Any]
    citation_validation: dict[str, Any]
    safety_validation: dict[str, Any]
    human_review_recommendation: str
    warnings: list[str]
    errors: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class OracleResearchReport:
    ticker: str
    company_name: str
    generated_at: str
    report_version: str
    alpha_score: float
    confidence: float
    setup_summary: str
    positive_case: list[str]
    negative_case: list[str]
    key_signals: list[str]
    key_risks: list[str]
    backtest_context: dict[str, Any]
    missing_data: list[dict[str, Any]]
    audit_status: str
    human_review_status: str
    citations: list[dict[str, Any]]
    disclaimer: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class RelayDigest:
    generated_at: str
    digest_type: str
    candidate_count: int
    top_candidates: list[dict[str, Any]]
    risk_summary: list[str]
    missing_data_summary: list[str]
    backtest_caveats: list[str]
    review_queue_summary: dict[str, Any]
    report_paths: list[str]
    disclaimer: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class HumanReviewRecord:
    review_id: str
    ticker: str
    created_at: str
    status: str
    reasons: list[str]
    linked_report_path: str
    linked_audit_path: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AgentRunResult:
    generated_at: str
    candidates_selected: int
    reports_generated: int
    reports_failed: int
    human_review_items_created: int
    output_paths: dict[str, str]
    warnings: list[str]
    errors: list[dict[str, Any]]
    audit_path: str | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AgentAuditRecord:
    agent_run_name: str
    agent_version: str
    generated_at: str
    config_hash: str
    input_file_hashes: dict[str, str]
    agents_run: list[str]
    candidates_selected: int
    reports_generated: int
    reports_failed: int
    human_review_items_created: int
    claim_check_summary: dict[str, Any]
    citation_check_summary: dict[str, Any]
    banned_language_summary: dict[str, Any]
    safety_check_summary: dict[str, Any]
    data_quality_summary: dict[str, Any]
    warnings: list[str]
    errors: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
