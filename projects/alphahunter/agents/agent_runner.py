"""Deterministic AlphaHunter research agent runner."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from agent_audit import file_hash, stable_hash, write_audit_file
from agent_io import DEFAULT_AGENT_CONFIG_PATH, DEFAULT_OUTPUT_DIR, ensure_output_dirs, load_agent_config, load_human_review_rules, resolve_path, write_json, write_text
from agent_registry import build_default_agent_registry
from agent_types import AgentAuditRecord, AgentRunResult, utc_now
from human_review import create_review_record, determine_human_review, write_review_item
from report_safety import banned_language_hits
from research_context import ResearchContextBuilder
from research_report_renderer import (
    render_analyst_memo,
    render_auditor_report,
    render_candidate_slate,
    render_digest,
    render_investigator_memo,
    render_oracle_report,
)


class AgentRunner:
    def __init__(
        self,
        config_path: str | Path = DEFAULT_AGENT_CONFIG_PATH,
        *,
        output_dir: str | Path = DEFAULT_OUTPUT_DIR,
        generated_at: str | None = None,
    ) -> None:
        self.config_path = resolve_path(config_path)
        self.config = load_agent_config(self.config_path)
        self.output_dir = ensure_output_dirs(output_dir)
        self.generated_at = generated_at or utc_now()
        self.registry = build_default_agent_registry()
        self.context_builder = ResearchContextBuilder(self.config)
        self.review_rules = load_human_review_rules()

    def run(self) -> AgentRunResult:
        global_context = self.context_builder.build_global_context()
        global_context["context_builder"] = self.context_builder
        run_context = {"generated_at": self.generated_at, "agent_version": self.config["agent_version"], "config": self.config}

        scout = self.registry.get_agent("SCOUT").run(global_context, run_context)
        candidate_slate = {"generated_at": self.generated_at, "candidates": scout["candidates"], "claims": scout["claims"], "citations": scout["citations"], "warnings": scout["warnings"]}
        candidate_json = write_json(self.output_dir / "candidates" / "latest_candidate_slate.json", candidate_slate)
        candidate_md = write_text(self.output_dir / "candidates" / "latest_candidate_slate.md", render_candidate_slate(candidate_slate))

        reports = []
        review_queue = []
        errors: list[dict[str, Any]] = []
        warnings: list[str] = []
        agents_run = ["SCOUT"]
        claim_summary = {"supported_claims": 0, "unsupported_claims": 0}
        citation_summary = {"citation_coverage_score": 1.0, "errors": []}
        safety_summary = {"passed": True, "hits": []}

        for candidate in candidate_slate["candidates"]:
            ticker = candidate["ticker"]
            try:
                ticker_context = self.context_builder.build_ticker_context(ticker)
                analyst = self.registry.get_agent("ANALYST").run(ticker_context, run_context)
                investigator = self.registry.get_agent("INVESTIGATOR").run(ticker_context, analyst, run_context)
                auditor = self.registry.get_agent("AUDITOR").run(ticker_context, analyst, investigator, run_context)
                oracle = self.registry.get_agent("ORACLE").run(ticker_context, analyst, investigator, auditor, run_context)
                agents_run.extend(["ANALYST", "INVESTIGATOR", "AUDITOR", "ORACLE"])

                analyst_json = write_json(self.output_dir / "memos" / f"{ticker}_analyst_memo.json", analyst)
                analyst_md = write_text(self.output_dir / "memos" / f"{ticker}_analyst_memo.md", render_analyst_memo(analyst))
                investigator_json = write_json(self.output_dir / "memos" / f"{ticker}_investigator_memo.json", investigator)
                investigator_md = write_text(self.output_dir / "memos" / f"{ticker}_investigator_memo.md", render_investigator_memo(investigator))
                auditor_json = write_json(self.output_dir / "audits" / f"{ticker}_audit_report.json", auditor)
                auditor_md = write_text(self.output_dir / "audits" / f"{ticker}_audit_report.md", render_auditor_report(auditor))
                report_json = write_json(self.output_dir / "reports" / f"{ticker}_research_report.json", oracle)
                report_md = write_text(self.output_dir / "reports" / f"{ticker}_research_report.md", render_oracle_report(oracle))
                oracle["report_path"] = str(report_json)

                status, reasons = determine_human_review(ticker_context, auditor, self.review_rules)
                review = create_review_record(ticker, self.generated_at, reasons, str(report_json), str(auditor_json))
                review_queue.append(review)
                write_review_item(review, self.output_dir)
                reports.append(oracle)

                claim_summary["supported_claims"] += auditor["claim_validation"].get("supported_claims", 0)
                claim_summary["unsupported_claims"] += auditor["claim_validation"].get("unsupported_claims", 0)
                citation_summary["errors"].extend(auditor["citation_validation"].get("errors", []))
                safety_summary["hits"].extend(oracle.get("safety_check", {}).get("hits", []))
                if auditor["errors"]:
                    warnings.extend(auditor["errors"])
            except Exception as exc:
                errors.append({"ticker": ticker, "error_state": type(exc).__name__, "message": str(exc)})

        relay = self.registry.get_agent("RELAY").run(candidate_slate, reports, review_queue, run_context)
        agents_run.append("RELAY")
        daily_json = write_json(self.output_dir / "digests" / "latest_daily_digest.json", relay["daily"])
        daily_md = write_text(self.output_dir / "digests" / "latest_daily_digest.md", render_digest(relay["daily"]))
        weekly_json = write_json(self.output_dir / "digests" / "latest_weekly_digest.json", relay["weekly"])
        weekly_md = write_text(self.output_dir / "digests" / "latest_weekly_digest.md", render_digest(relay["weekly"]))
        review_queue_json = write_json(self.output_dir / "review_queue" / "latest_review_queue.json", review_queue)

        output_paths = {
            "candidate_slate_json": str(candidate_json),
            "candidate_slate_markdown": str(candidate_md),
            "daily_digest_json": str(daily_json),
            "daily_digest_markdown": str(daily_md),
            "weekly_digest_json": str(weekly_json),
            "weekly_digest_markdown": str(weekly_md),
            "review_queue": str(review_queue_json),
        }

        summary = {
            "generated_at": self.generated_at,
            "agent_run_name": self.config["agent_run_name"],
            "candidates_selected": len(candidate_slate["candidates"]),
            "reports_generated": len(reports),
            "reports_failed": len(errors),
            "human_review_items_created": len(review_queue),
            "agents_run": sorted(set(agents_run)),
            "warnings": warnings,
            "errors": errors,
        }
        summary_json = write_json(self.output_dir / "latest_agent_run_summary.json", summary)
        errors_json = write_json(self.output_dir / "latest_agent_run_errors.json", errors)
        summary_md = write_text(self.output_dir / "latest_agent_run_summary.md", self._render_summary(summary))
        output_paths.update({"summary": str(summary_json), "errors": str(errors_json), "summary_markdown": str(summary_md)})

        safety_hits = banned_language_hits(str(summary) + str(reports) + str(relay))
        safety_summary["passed"] = not safety_hits
        safety_summary["hits"] = sorted(set(safety_summary["hits"] + safety_hits))

        audit = AgentAuditRecord(
            agent_run_name=self.config["agent_run_name"],
            agent_version=self.config["agent_version"],
            generated_at=self.generated_at,
            config_hash=stable_hash(self.config),
            input_file_hashes=self._input_hashes(),
            agents_run=sorted(set(agents_run)),
            candidates_selected=len(candidate_slate["candidates"]),
            reports_generated=len(reports),
            reports_failed=len(errors),
            human_review_items_created=len(review_queue),
            claim_check_summary=claim_summary,
            citation_check_summary=citation_summary,
            banned_language_summary=safety_summary,
            safety_check_summary=safety_summary,
            data_quality_summary={"missing_data_items": sum(len(report.get("missing_data", [])) for report in reports)},
            warnings=warnings,
            errors=errors,
        )
        audit_path = write_audit_file(audit, self.output_dir)
        output_paths["audit"] = str(audit_path)

        return AgentRunResult(
            generated_at=self.generated_at,
            candidates_selected=len(candidate_slate["candidates"]),
            reports_generated=len(reports),
            reports_failed=len(errors),
            human_review_items_created=len(review_queue),
            output_paths=output_paths,
            warnings=warnings,
            errors=errors,
            audit_path=str(audit_path),
        )

    def _input_hashes(self) -> dict[str, str]:
        keys = ["score_file", "top_score_file", "signal_file", "evidence_index_file", "backtest_summary_file", "backtest_result_file"]
        return {key: file_hash(resolve_path(self.config[key])) for key in keys}

    def _render_summary(self, summary: dict[str, Any]) -> str:
        return "\n".join([
            "# AlphaHunter Research Agent Run",
            "",
            f"- Generated at: {summary['generated_at']}",
            f"- Candidates selected: {summary['candidates_selected']}",
            f"- Reports generated: {summary['reports_generated']}",
            f"- Human review items: {summary['human_review_items_created']}",
            "",
            "## Agents Run",
            *[f"- {agent}" for agent in summary["agents_run"]],
            "",
            "Research outputs require human review before external use.",
            "",
        ])


def run_research_agents(config_path: str | Path = DEFAULT_AGENT_CONFIG_PATH, output_dir: str | Path = DEFAULT_OUTPUT_DIR, generated_at: str | None = None) -> AgentRunResult:
    return AgentRunner(config_path=config_path, output_dir=output_dir, generated_at=generated_at).run()
