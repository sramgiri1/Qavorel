"""Deterministic AlphaHunter research agents and registry."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from agent_contracts import make_output_contract
from agent_io import AGENTS_DIR
from agent_types import AgentClaim, AgentCitation, CandidateRecord, utc_now
from citation_checker import check_citations
from claim_checker import check_claims
from human_review import determine_human_review
from report_safety import REQUIRED_ORACLE_DISCLAIMER, check_report_safety


def _claim(claim_id: str, text: str, claim_type: str, evidence_ids: list[str], source_paths: list[str], confidence: float) -> dict[str, Any]:
    return AgentClaim(
        claim_id=claim_id,
        claim_text=text,
        claim_type=claim_type,
        evidence_ids=evidence_ids,
        source_paths=source_paths,
        confidence=confidence,
        data_quality={"quality_status": "valid"},
    ).to_dict()


def _citation(citation_id: str, source_path: str, citation_type: str = "evidence", evidence_id: str | None = None, score_id: str | None = None, signal_id: str | None = None, backtest_result_id: str | None = None, value: Any = None) -> dict[str, Any]:
    return AgentCitation(
        citation_id=citation_id,
        citation_type=citation_type,
        evidence_id=evidence_id,
        score_id=score_id,
        signal_id=signal_id,
        backtest_result_id=backtest_result_id,
        source_path=source_path,
        quote_or_value=value,
        notes=["Deterministic Phase 7 citation."],
    ).to_dict()


def _component(score: dict[str, Any], name: str) -> float:
    for component in score.get("component_scores", []):
        if component.get("component_name") == name:
            return float(component.get("score", 0))
    return 0.0


def _evidence_claims(package: dict[str, Any], section: str, limit: int = 3) -> list[dict[str, Any]]:
    return package.get(section, [])[:limit]


class ScoutAgent:
    agent_name = "SCOUT"

    def run(self, global_context: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
        config = global_context["config"]["candidate_selection"]
        evidence_by_ticker = {item["ticker"]: item for item in global_context["evidence_index"].get("packages", [])}
        candidates = []
        claims = []
        citations = []
        for score in sorted(global_context["scores"], key=lambda item: (item.get("total_score", 0), item.get("confidence", 0)), reverse=True):
            ticker = score["ticker"]
            evidence_index = evidence_by_ticker.get(ticker)
            if score.get("total_score", 0) < config["min_alpha_score"] or score.get("confidence", 0) < config["min_confidence"]:
                continue
            if config["require_evidence_package"] and not evidence_index:
                continue
            if evidence_index and evidence_index.get("audit_status") == "failed":
                continue
            evidence_path = evidence_index.get("json_path") if evidence_index else ""
            package = global_context["context_builder"].build_ticker_context(ticker)["evidence_package"]
            positive = _evidence_claims(package, "positive_evidence", 3)
            negative = _evidence_claims(package, "negative_evidence", 3)
            reason = f"{ticker} met the configured score, confidence, evidence, and backtest-context filters."
            candidate = CandidateRecord(
                ticker=ticker,
                company_id=score["company_id"],
                company_name=f"{ticker} research candidate",
                alpha_score=score["total_score"],
                confidence=score["confidence"],
                evidence_package_id=package["id"],
                evidence_package_path=evidence_path,
                main_positive_signals=[item["claim"] for item in positive],
                main_negative_signals=[item["claim"] for item in negative],
                risk_penalty=_risk_penalty(score),
                missing_data_summary=package.get("missing_data", []),
                backtest_context={"summary_path": global_context["config"]["backtest_summary_file"], "validation_status": global_context["backtest_summary"].get("validation_status")},
                selection_reason=reason,
                human_review_required=True,
            ).to_dict()
            candidates.append(candidate)
            evidence_ids = [item["evidence_id"] for item in positive[:1] or negative[:1]]
            claims.append(_claim(f"claim_scout_{ticker}", reason, "candidate_selection", evidence_ids, [evidence_path], score["confidence"]))
            if evidence_ids:
                citations.append(_citation(f"citation_scout_{ticker}", evidence_path, evidence_id=evidence_ids[0], value=score["total_score"]))
            if len(candidates) >= config["top_n"]:
                break
        return {
            "agent_name": self.agent_name,
            "generated_at": context["generated_at"],
            "candidates": candidates,
            "claims": claims,
            "citations": citations,
            "warnings": [],
            "output_contract": make_output_contract(
                agent_name=self.agent_name,
                task_id="candidate_slate",
                status="passed",
                generated_at=context["generated_at"],
                inputs_used=["scores", "evidence", "backtest_summary"],
                claims=claims,
                citations=citations,
                evidence_ids=[eid for claim in claims for eid in claim.get("evidence_ids", [])],
                source_paths=[path for claim in claims for path in claim.get("source_paths", [])],
                confidence=1.0,
            ),
        }


class AnalystAgent:
    agent_name = "ANALYST"

    def run(self, ticker_context: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
        package = ticker_context["evidence_package"]
        score = ticker_context["score"]
        positive = _evidence_claims(package, "positive_evidence", 6)
        negative = _evidence_claims(package, "negative_evidence", 3)
        setup = f"{ticker_context['ticker']} has an evidence-backed setup with Alpha Score {score['total_score']} and confidence {score['confidence']}."
        claims = [
            _claim(f"claim_analyst_score_{ticker_context['ticker']}", setup, "score", [positive[0]["evidence_id"]] if positive else [], [ticker_context["evidence_package_path"]], score["confidence"])
        ]
        citations = [_citation(f"citation_analyst_{ticker_context['ticker']}", ticker_context["evidence_package_path"], evidence_id=positive[0]["evidence_id"], score_id=score["id"], value=score["total_score"])] if positive else []
        return {
            "ticker": ticker_context["ticker"],
            "generated_at": context["generated_at"],
            "memo_version": context["agent_version"],
            "setup_summary": setup,
            "positive_evidence_summary": [item["claim"] for item in positive],
            "growth_setup": f"Growth component score: {_component(score, 'growth')}.",
            "acceleration_setup": f"Acceleration component score: {_component(score, 'acceleration')}.",
            "technical_setup": f"Technical momentum component score: {_component(score, 'technical_momentum')}.",
            "valuation_reasonableness_context": f"Valuation reasonableness component score: {_component(score, 'valuation_reasonableness')}.",
            "tailwind_context": f"Industry tailwind component score: {_component(score, 'industry_tailwind')}.",
            "key_watch_items": ["Monitor whether positive signal evidence remains current.", "Monitor whether backtest caveats change."],
            "risks_acknowledged": [item["claim"] for item in negative] or ["No negative evidence item was selected by the package cap."],
            "claims": claims,
            "citations": citations,
            "human_review_status": "required",
        }


class InvestigatorAgent:
    agent_name = "INVESTIGATOR"

    def run(self, ticker_context: dict[str, Any], analyst_memo: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
        package = ticker_context["evidence_package"]
        score = ticker_context["score"]
        negative = _evidence_claims(package, "negative_evidence", 6)
        missing = package.get("missing_data", [])
        if negative:
            evidence_ids = [negative[0]["evidence_id"]]
            claim_text = f"{ticker_context['ticker']} has risk evidence that must be weighed against the positive setup."
        else:
            evidence_ids = []
            claim_text = f"{ticker_context['ticker']} has limited negative evidence in the current package, so missing-data review remains important."
        claims = [_claim(f"claim_investigator_{ticker_context['ticker']}", claim_text, "risk", evidence_ids, [ticker_context["evidence_package_path"]], score["confidence"])]
        citations = [_citation(f"citation_investigator_{ticker_context['ticker']}", ticker_context["evidence_package_path"], evidence_id=evidence_ids[0] if evidence_ids else None, score_id=score["id"])]
        return {
            "ticker": ticker_context["ticker"],
            "generated_at": context["generated_at"],
            "memo_version": context["agent_version"],
            "bear_case_summary": claim_text,
            "risk_evidence_summary": [item["claim"] for item in negative] or ["Risk review found no capped negative evidence item; this is a limitation."],
            "missing_data_warnings": [f"{item.get('field')}: {item.get('reason')}" for item in missing] or ["No missing data recorded in the package."],
            "valuation_concerns": ["Review valuation reasonableness evidence and missing valuation inputs."],
            "quality_concerns": ["Review profitability and balance-sheet related signals."],
            "technical_weakness": ["Review technical evidence for trend deterioration."],
            "dilution_or_leverage_concerns": ["Review risk flags and debt-related quality signals."],
            "backtest_limitations": ["Backtest results are historical fixture-mode context and should not be treated as predictive."],
            "confidence_concerns": ["Confidence can decline if evidence becomes stale or incomplete."],
            "claims": claims,
            "citations": citations,
            "human_review_status": "required",
        }


class AuditorAgent:
    agent_name = "AUDITOR"

    def run(self, ticker_context: dict[str, Any], analyst_memo: dict[str, Any], investigator_memo: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
        claims = analyst_memo.get("claims", []) + investigator_memo.get("claims", [])
        citations = analyst_memo.get("citations", []) + investigator_memo.get("citations", [])
        claim_result = check_claims(claims, ticker_context["evidence_package"])
        citation_result = check_citations(citations, ticker_context["evidence_package"], ticker_context["score"], ticker_context["signals"], ticker_context["backtest_result"])
        text = str(analyst_memo) + str(investigator_memo)
        safety = check_report_safety({"key_risks": investigator_memo.get("risk_evidence_summary"), "missing_data": ticker_context["missing_data"], "backtest_context": ticker_context["backtest_summary"], "human_review_status": "required", "text": text}, require_disclaimer=False)
        errors = claim_result["errors"] + citation_result["errors"] + safety["errors"]
        status = "passed" if not errors else "failed"
        return {
            "ticker": ticker_context["ticker"],
            "generated_at": context["generated_at"],
            "status": status,
            "claim_validation": claim_result,
            "citation_validation": citation_result,
            "safety_validation": safety,
            "human_review_recommendation": "required",
            "warnings": [],
            "errors": errors,
            "claims": claims,
            "citations": citations,
        }


class OracleAgent:
    agent_name = "ORACLE"

    def run(self, ticker_context: dict[str, Any], analyst_memo: dict[str, Any], investigator_memo: dict[str, Any], auditor_report: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
        score = ticker_context["score"]
        status = "required"
        report = {
            "ticker": ticker_context["ticker"],
            "company_name": ticker_context["company_name"],
            "generated_at": context["generated_at"],
            "report_version": context["agent_version"],
            "alpha_score": score["total_score"],
            "confidence": score["confidence"],
            "setup_summary": analyst_memo["setup_summary"],
            "positive_case": analyst_memo["positive_evidence_summary"],
            "negative_case": investigator_memo["risk_evidence_summary"],
            "key_signals": [item["claim"] for item in _evidence_claims(ticker_context["evidence_package"], "positive_evidence", 5)],
            "key_risks": investigator_memo["risk_evidence_summary"],
            "backtest_context": {
                "summary_path": context["config"]["backtest_summary_file"],
                "validation_status": ticker_context["backtest_summary"].get("validation_status"),
                "caveat": "Backtest context is historical and assumption-dependent."
            },
            "missing_data": ticker_context["missing_data"],
            "audit_status": auditor_report["status"] if auditor_report["status"] == "passed" else "needs_revision",
            "human_review_status": status,
            "citations": analyst_memo.get("citations", []) + investigator_memo.get("citations", []),
            "disclaimer": REQUIRED_ORACLE_DISCLAIMER,
            "claims": analyst_memo.get("claims", []) + investigator_memo.get("claims", []),
        }
        safety = check_report_safety(report, require_disclaimer=True)
        report["safety_check"] = safety
        if auditor_report["status"] != "passed":
            report["audit_status"] = "needs_revision"
        return report


class RelayAgent:
    agent_name = "RELAY"

    def run(self, candidate_slate: dict[str, Any], reports: list[dict[str, Any]], review_queue: list[dict[str, Any]], context: dict[str, Any]) -> dict[str, Any]:
        base = {
            "generated_at": context["generated_at"],
            "candidate_count": len(candidate_slate.get("candidates", [])),
            "top_candidates": candidate_slate.get("candidates", [])[:5],
            "risk_summary": [risk for report in reports for risk in report.get("key_risks", [])[:2]],
            "missing_data_summary": [str(item) for report in reports for item in report.get("missing_data", [])[:2]],
            "backtest_caveats": ["Backtest context is historical and assumption-dependent."],
            "review_queue_summary": {"items": len(review_queue), "required": sum(1 for item in review_queue if item.get("status") == "required")},
            "report_paths": [report.get("report_path", "") for report in reports],
            "disclaimer": "Research digest for review workflow only. It is not a trade instruction.",
        }
        return {
            "daily": {**base, "digest_type": "daily"},
            "weekly": {**base, "digest_type": "weekly", "candidate_changes": [], "new_candidates": [], "removed_candidates": [], "score_changes": [], "risk_changes": []},
        }


def _risk_penalty(score: dict[str, Any]) -> float:
    for note in score.get("notes", []):
        if note.startswith("risk_penalty="):
            try:
                return float(note.split("=", 1)[1])
            except ValueError:
                return 0.0
    return 0.0


class AgentRegistry:
    def __init__(self) -> None:
        self._agents: dict[str, Any] = {}

    def register_agent(self, agent_name: str, agent_instance: Any) -> None:
        self._agents[agent_name] = agent_instance

    def get_agent(self, agent_name: str) -> Any:
        return self._agents[agent_name]

    def list_agents(self) -> list[str]:
        return sorted(self._agents)

    def run_agent(self, agent_name: str, input_contract: dict[str, Any], context: dict[str, Any]) -> Any:
        return self.get_agent(agent_name).run(input_contract, context)

    def validate_agent_output(self, agent_name: str, output: dict[str, Any]) -> bool:
        return output is not None and isinstance(output, dict)

    def load_agent_definitions(self) -> dict[str, str]:
        definitions = {}
        for path in (AGENTS_DIR / "definitions").glob("*.agent.md"):
            definitions[path.stem.split(".")[0].upper()] = path.read_text(encoding="utf-8")
        return definitions


def build_default_agent_registry() -> AgentRegistry:
    registry = AgentRegistry()
    registry.register_agent("SCOUT", ScoutAgent())
    registry.register_agent("ANALYST", AnalystAgent())
    registry.register_agent("INVESTIGATOR", InvestigatorAgent())
    registry.register_agent("AUDITOR", AuditorAgent())
    registry.register_agent("ORACLE", OracleAgent())
    registry.register_agent("RELAY", RelayAgent())
    return registry
