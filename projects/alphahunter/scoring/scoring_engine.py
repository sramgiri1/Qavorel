"""Scoring engine for Alpha Score v1."""

from __future__ import annotations

import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from alpha_score_v1 import calculate_alpha_score
from scoring_audit import file_hash, stable_hash, write_audit_file
from scoring_config import (
    DEFAULT_SCORING_CONFIG_PATH,
    load_component_definitions,
    load_industry_tailwind_rules,
    load_scoring_config,
    resolve_path,
)
from scoring_io import DEFAULT_OUTPUT_DIR, ensure_output_dir, read_json, write_json, write_text
from scoring_registry import build_default_scoring_registry
from scoring_types import (
    ScoreAuditRecord,
    ScoreBatchResult,
    ScoreInputBundle,
    ScoringContext,
    build_data_quality,
    utc_now,
)

SCORING_DIR = Path(__file__).resolve().parent
ALPHAHUNTER_DIR = SCORING_DIR.parent
PROVIDERS_DIR = ALPHAHUNTER_DIR / "providers"

if str(PROVIDERS_DIR) not in sys.path:
    sys.path.insert(0, str(PROVIDERS_DIR))

from normalization.schema_validator import validate_record


DISCLAIMER = (
    "Alpha Score v1 is a deterministic research-prioritization score. "
    "It is not investment advice, not a trade recommendation, "
    "not a price target, and not a promise of returns."
)


class ScoringEngine:
    def __init__(
        self,
        config_path: str | Path = DEFAULT_SCORING_CONFIG_PATH,
        *,
        output_dir: str | Path = DEFAULT_OUTPUT_DIR,
        generated_at: str | None = None,
    ) -> None:
        self.config_path = resolve_path(config_path)
        self.config = load_scoring_config(self.config_path)
        self.output_dir = Path(output_dir)
        self.generated_at = generated_at or utc_now()
        self.registry = build_default_scoring_registry()

    def run(self, *, write_outputs: bool = True) -> ScoreBatchResult:
        signal_file = resolve_path(self.config["signal_file"])
        universe_file = resolve_path(self.config["universe_file"])
        signals = read_json(signal_file)
        universe = self._load_universe(universe_file)
        universe_name = self._load_universe_name(universe_file)
        grouped_signals = self._group_signals(signals)
        context = ScoringContext(
            generated_at=self.generated_at,
            score_name=self.config["score_name"],
            score_version=self.config["score_version"],
            calculation_version=self.config["calculation_version"],
            component_definitions=load_component_definitions(),
            scoring_config=self.config,
            industry_tailwind_rules=load_industry_tailwind_rules(),
        )

        score_results = []
        valid_score_records: list[dict[str, Any]] = []
        errors: list[dict[str, Any]] = []
        warnings: list[str] = []
        ticker_level_status: dict[str, dict[str, Any]] = {}
        validation_error_summary: Counter[str] = Counter()

        for universe_record in universe:
            ticker = universe_record["ticker"]
            signals_by_name = grouped_signals.get(ticker, {})
            bundle = self._build_bundle(universe_record, signals_by_name)
            if not signals_by_name:
                error = self._structured_error(ticker, universe_record, ["signals"], [])
                errors.append(error)
                ticker_level_status[ticker] = {"status": "failed", "errors": [error]}
                continue
            component_scores = self.registry.run_all_components(bundle, context)
            score_result = calculate_alpha_score(bundle, context, component_scores)
            record_errors = validate_record(score_result.score_record, "score.schema.json")
            if record_errors:
                validation_error_summary[ticker] += len(record_errors)
                errors.append(
                    {
                        "ticker": ticker,
                        "error_state": {"has_error": True, "error_code": "validation_error", "message": "; ".join(record_errors)},
                        "missing_inputs": [],
                        "validation_errors": record_errors,
                        "data_quality": score_result.data_quality,
                        "notes": ["Score failed Phase 1 score schema validation."],
                    }
                )
                ticker_level_status[ticker] = {
                    "status": "failed",
                    "total_score": score_result.total_score,
                    "validation_errors": record_errors,
                    "explanation": score_result.explanation.to_dict(),
                }
                continue
            score_results.append(score_result)
            valid_score_records.append(score_result.score_record)
            status = "partial" if score_result.missing_data_notes or score_result.confidence < 0.85 else "scored"
            ticker_level_status[ticker] = {
                "status": status,
                "total_score": score_result.total_score,
                "positive_score_raw": score_result.positive_score_raw,
                "positive_score_normalized": score_result.positive_score_normalized,
                "risk_penalty": score_result.risk_penalty,
                "confidence": score_result.confidence,
                "confidence_band": score_result.confidence_band,
                "component_scores": [component.to_dict() for component in score_result.component_scores],
                "explanation": score_result.explanation.to_dict(),
            }

        score_results.sort(key=lambda result: (-result.total_score, result.ticker))
        valid_score_records = [result.score_record for result in score_results]
        scored_tickers = len(score_results)
        partial_tickers = sum(1 for result in score_results if result.missing_data_notes or result.confidence < 0.85)
        failed_tickers = len(universe) - scored_tickers
        summary = self._summary(
            universe_name=universe_name,
            score_results=score_results,
            total_tickers=len(universe),
            scored_tickers=scored_tickers,
            partial_tickers=partial_tickers,
            failed_tickers=failed_tickers,
            warnings=warnings,
            errors=errors,
        )
        audit_record = ScoreAuditRecord(
            score_name=self.config["score_name"],
            score_version=self.config["score_version"],
            generated_at=self.generated_at,
            config_hash=stable_hash(self.config),
            signal_file_hash=file_hash(signal_file),
            universe_file_hash=file_hash(universe_file),
            calculation_version=self.config["calculation_version"],
            total_tickers=len(universe),
            scored_tickers=scored_tickers,
            partial_tickers=partial_tickers,
            failed_tickers=failed_tickers,
            score_distribution=self._score_distribution(score_results),
            component_score_distribution=self._component_distribution(score_results),
            risk_penalty_distribution=self._risk_distribution(score_results),
            confidence_distribution=self._confidence_distribution(score_results),
            missing_data_summary=self._missing_data_summary(score_results),
            validation_error_summary=dict(validation_error_summary),
            ticker_level_status=ticker_level_status,
            warnings=warnings,
            errors=errors,
        )

        audit_path: str | None = None
        output_paths: dict[str, str] = {}
        if write_outputs:
            audit_path_obj = write_audit_file(audit_record, output_dir=self.output_dir)
            output_paths = self._write_outputs(valid_score_records, score_results, summary, errors, audit_path_obj)
            audit_path = str(audit_path_obj)

        return ScoreBatchResult(
            generated_at=self.generated_at,
            score_name=self.config["score_name"],
            score_version=self.config["score_version"],
            universe_name=universe_name,
            total_tickers=len(universe),
            scored_tickers=scored_tickers,
            partial_tickers=partial_tickers,
            failed_tickers=failed_tickers,
            scores=valid_score_records,
            errors=errors,
            warnings=warnings,
            audit_path=audit_path,
            output_paths=output_paths,
        )

    def _load_universe(self, universe_file: Path) -> list[dict[str, Any]]:
        records = read_json(universe_file)
        if not isinstance(records, list):
            raise ValueError("Universe file must contain a list.")
        return [record for record in records if record.get("included", True)]

    def _load_universe_name(self, universe_file: Path) -> str:
        summary_path = universe_file.parent / "latest_summary.json"
        if summary_path.exists():
            summary = read_json(summary_path)
            if isinstance(summary, dict) and summary.get("universe_name"):
                return summary["universe_name"]
        return "unknown_universe"

    def _group_signals(self, signals: list[dict[str, Any]]) -> dict[str, dict[str, dict[str, Any]]]:
        grouped: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
        for signal in signals:
            grouped[signal["ticker"]][signal["signal_name"]] = signal
        return grouped

    def _build_bundle(self, universe_record: dict[str, Any], signals_by_name: dict[str, dict[str, Any]]) -> ScoreInputBundle:
        source_references = []
        for signal in signals_by_name.values():
            if signal.get("source_reference"):
                source_references.append(signal["source_reference"])
        valid_count = sum(1 for signal in signals_by_name.values() if not signal.get("error_state", {}).get("has_error"))
        return ScoreInputBundle(
            ticker=universe_record["ticker"],
            company_id=universe_record.get("company_id") or f"company_{universe_record['ticker']}",
            universe_record=universe_record,
            signals_by_name=signals_by_name,
            signal_quality_summary={
                "total_signals": len(signals_by_name),
                "valid_signals": valid_count,
                "structured_error_count": len(signals_by_name) - valid_count,
            },
            source_references=source_references,
        )

    def _structured_error(
        self,
        ticker: str,
        universe_record: dict[str, Any],
        missing_inputs: list[str],
        available_inputs: list[str],
    ) -> dict[str, Any]:
        return {
            "ticker": ticker,
            "error_state": {
                "has_error": True,
                "error_code": "missing_inputs",
                "message": "Score could not be calculated because required signals were unavailable.",
            },
            "missing_inputs": missing_inputs,
            "available_inputs": available_inputs,
            "validation_errors": [],
            "data_quality": build_data_quality(
                generated_at=self.generated_at,
                quality_status="invalid",
                completeness_score=0.0,
                freshness_score=0.0,
                consistency_score=0.0,
                missing_fields=missing_inputs,
            ),
            "confidence": 0.0,
            "notes": [f"company_id={universe_record.get('company_id')}"],
        }

    def _summary(
        self,
        *,
        universe_name: str,
        score_results: list[Any],
        total_tickers: int,
        scored_tickers: int,
        partial_tickers: int,
        failed_tickers: int,
        warnings: list[str],
        errors: list[dict[str, Any]],
    ) -> dict[str, Any]:
        scores = [result.total_score for result in score_results]
        return {
            "generated_at": self.generated_at,
            "score_name": self.config["score_name"],
            "score_version": self.config["score_version"],
            "universe_name": universe_name,
            "total_tickers": total_tickers,
            "scored_tickers": scored_tickers,
            "partial_tickers": partial_tickers,
            "failed_tickers": failed_tickers,
            "average_score": statistics.mean(scores) if scores else None,
            "median_score": statistics.median(scores) if scores else None,
            "highest_score": max(scores) if scores else None,
            "lowest_score": min(scores) if scores else None,
            "score_distribution": self._score_distribution(score_results),
            "component_score_summary": self._component_distribution(score_results),
            "risk_penalty_summary": self._risk_distribution(score_results),
            "confidence_summary": self._confidence_distribution(score_results),
            "missing_data_summary": self._missing_data_summary(score_results),
            "warnings": warnings,
            "errors": errors,
            "disclaimer": DISCLAIMER,
        }

    def _score_distribution(self, score_results: list[Any]) -> dict[str, int]:
        buckets = Counter()
        for result in score_results:
            score = result.total_score
            if score < 20:
                buckets["0_20"] += 1
            elif score < 40:
                buckets["20_40"] += 1
            elif score < 60:
                buckets["40_60"] += 1
            elif score < 80:
                buckets["60_80"] += 1
            else:
                buckets["80_100"] += 1
        return dict(buckets)

    def _component_distribution(self, score_results: list[Any]) -> dict[str, dict[str, float]]:
        by_component: dict[str, list[float]] = defaultdict(list)
        for result in score_results:
            for component in result.component_scores:
                by_component[component.component_name].append(component.raw_score)
        return {
            name: {
                "average": statistics.mean(values),
                "min": min(values),
                "max": max(values),
            }
            for name, values in by_component.items()
            if values
        }

    def _risk_distribution(self, score_results: list[Any]) -> dict[str, int]:
        buckets = Counter()
        for result in score_results:
            penalty = result.risk_penalty
            if penalty == 0:
                buckets["0"] += 1
            elif penalty >= -5:
                buckets["-1_to_-5"] += 1
            elif penalty >= -15:
                buckets["-6_to_-15"] += 1
            else:
                buckets["-16_to_-25"] += 1
        return dict(buckets)

    def _confidence_distribution(self, score_results: list[Any]) -> dict[str, int]:
        return dict(Counter(result.confidence_band for result in score_results))

    def _missing_data_summary(self, score_results: list[Any]) -> dict[str, int]:
        counter: Counter[str] = Counter()
        for result in score_results:
            for field in result.data_quality.get("missing_fields", []):
                counter[field] += 1
        return dict(counter)

    def _write_outputs(
        self,
        scores: list[dict[str, Any]],
        score_results: list[Any],
        summary: dict[str, Any],
        errors: list[dict[str, Any]],
        audit_path: Path,
    ) -> dict[str, str]:
        output_dir = ensure_output_dir(self.output_dir)
        scores_path = output_dir / "latest_scores.json"
        top_path = output_dir / f"top_{self.config['output']['top_n']}.json"
        summary_path = output_dir / "latest_score_summary.json"
        errors_path = output_dir / "latest_score_errors.json"
        markdown_path = output_dir / "latest_scores.md"

        write_json(scores_path, scores)
        write_json(top_path, scores[: self.config["output"]["top_n"]])
        write_json(summary_path, summary)
        write_json(errors_path, errors)
        write_text(markdown_path, self._markdown(score_results, summary))
        return {
            "latest_scores": str(scores_path),
            "top_50": str(top_path),
            "latest_score_summary": str(summary_path),
            "latest_score_errors": str(errors_path),
            "latest_scores_md": str(markdown_path),
            "audit": str(audit_path),
        }

    def _markdown(self, score_results: list[Any], summary: dict[str, Any]) -> str:
        lines = [
            f"# {summary['score_name']} Scores",
            "",
            f"Build timestamp: `{summary['generated_at']}`",
            f"Universe: `{summary['universe_name']}`",
            f"Score version: `{summary['score_version']}`",
            f"Total scored tickers: `{summary['scored_tickers']}`",
            "",
            "## Config Summary",
            "",
            "- Positive components sum to 95 raw points.",
            "- Positive score is normalized from 95 to 100.",
            "- Risk penalty is added after positive normalization and clamped to 0-100.",
            "",
            "## Top 50",
            "",
            "| Ticker | Score | Confidence | Growth | Acceleration | Profitability | Technical | Volume | Valuation | Tailwind | Risk Penalty |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
        for result in score_results[: self.config["output"]["top_n"]]:
            components = {component.component_name: component.raw_score for component in result.component_scores}
            lines.append(
                f"| {result.ticker} | {result.total_score:.2f} | {result.confidence:.2f} | "
                f"{components.get('growth', 0):.2f} | {components.get('acceleration', 0):.2f} | "
                f"{components.get('profitability', 0):.2f} | {components.get('technical_momentum', 0):.2f} | "
                f"{components.get('volume_accumulation', 0):.2f} | {components.get('valuation_reasonableness', 0):.2f} | "
                f"{components.get('industry_tailwind', 0):.2f} | {components.get('risk_penalty', 0):.2f} |"
            )
        lines.extend(
            [
                "",
                "## Component Score Legend",
                "",
                "- Growth: 0-20",
                "- Acceleration: 0-20",
                "- Profitability: 0-10",
                "- Technical momentum: 0-15",
                "- Volume behavior: 0-10",
                "- Valuation reasonableness: 0-10",
                "- Industry tailwind: 0-10",
                "",
                "## Risk Penalty Legend",
                "",
                "- Risk penalty range: -25 to 0",
                "- Multiple raw risk flags can stack before clamping.",
                "",
                "## Confidence Legend",
                "",
                "- high: 0.85 to 1.00",
                "- medium: 0.65 to 0.85",
                "- low: 0.40 to 0.65",
                "- very_low: below 0.40",
                "",
                "## Missing Data Summary",
                "",
            ]
        )
        if summary["missing_data_summary"]:
            for field, count in sorted(summary["missing_data_summary"].items()):
                lines.append(f"- `{field}`: {count}")
        else:
            lines.append("- None")
        lines.extend(["", "## Disclaimer", "", DISCLAIMER, ""])
        return "\n".join(lines)


def calculate_scores(
    config_path: str | Path = DEFAULT_SCORING_CONFIG_PATH,
    *,
    output_dir: str | Path = DEFAULT_OUTPUT_DIR,
    generated_at: str | None = None,
    write_outputs: bool = True,
) -> ScoreBatchResult:
    return ScoringEngine(
        config_path=config_path,
        output_dir=output_dir,
        generated_at=generated_at,
    ).run(write_outputs=write_outputs)
