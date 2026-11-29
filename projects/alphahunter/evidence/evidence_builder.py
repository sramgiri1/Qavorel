"""Build auditable evidence packages from AlphaHunter scores and signals."""

from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from claim_builder import ClaimBuilder
from collectors import (
    acceleration_evidence_collector,
    growth_evidence_collector,
    missing_data_collector,
    profitability_evidence_collector,
    risk_evidence_collector,
    score_evidence_collector,
    tailwind_evidence_collector,
    technical_evidence_collector,
    valuation_evidence_collector,
    volume_evidence_collector,
)
from evidence_audit import file_hash, stable_hash, write_audit_file
from evidence_config import DEFAULT_EVIDENCE_CONFIG_PATH, load_evidence_config, resolve_path
from evidence_io import DEFAULT_OUTPUT_DIR, ensure_output_dir, read_json, write_json, write_text
from evidence_renderer import render_package_markdown, render_summary_markdown
from evidence_types import (
    EvidenceAuditRecord,
    EvidenceBuildResult,
    EvidenceInputBundle,
    EvidenceItem,
    build_data_quality,
    build_source_reference,
    utc_now,
)
from evidence_validator import EvidenceValidator
from source_linker import SourceLinker, dedupe_source_references


COLLECTORS = [
    score_evidence_collector,
    growth_evidence_collector,
    acceleration_evidence_collector,
    profitability_evidence_collector,
    technical_evidence_collector,
    volume_evidence_collector,
    valuation_evidence_collector,
    tailwind_evidence_collector,
    risk_evidence_collector,
]


class EvidenceBuilder:
    def __init__(
        self,
        config_path: str | Path = DEFAULT_EVIDENCE_CONFIG_PATH,
        output_dir: str | Path = DEFAULT_OUTPUT_DIR,
        generated_at: str | None = None,
    ) -> None:
        self.config_path = resolve_path(config_path)
        self.config = load_evidence_config(self.config_path)
        self.output_dir = ensure_output_dir(output_dir)
        self.generated_at = generated_at or utc_now()
        self.claim_builder = ClaimBuilder()
        self.linker = SourceLinker(self.generated_at)
        self.validator = EvidenceValidator()

    def build(self) -> EvidenceBuildResult:
        scores = self._load_records("score_file")
        top_scores = self._load_records("top_score_file")
        signals = self._load_records("signal_file")
        universe = self._load_records("universe_file")

        selected_scores = self._select_scores(scores, top_scores)
        signals_by_ticker = self._group_signals(signals)
        universe_by_ticker = {record["ticker"]: record for record in universe}

        packages: list[dict[str, Any]] = []
        errors: list[dict[str, Any]] = []
        warnings: list[str] = []
        index_packages: list[dict[str, Any]] = []
        ticker_level_status: dict[str, dict[str, Any]] = {}
        validation_error_summary: Counter[str] = Counter()
        banned_language_hits: Counter[str] = Counter()
        missing_data_summary: Counter[str] = Counter()
        evidence_count_by_type: Counter[str] = Counter()
        evidence_count_by_category: Counter[str] = Counter()
        source_reference_counts: Counter[str] = Counter()

        for score in selected_scores:
            ticker = score["ticker"]
            bundle = EvidenceInputBundle(
                ticker=ticker,
                company_id=score["company_id"],
                universe_record=universe_by_ticker.get(ticker, {}),
                score_record=score,
                signals_by_name=signals_by_ticker.get(ticker, {}),
                source_references=[],
            )
            try:
                package, internal_items, validation_errors, validation_warnings, missing_data = self._build_package(bundle)
                json_path = self.output_dir / "packages" / f"{ticker}_evidence.json"
                md_path = self.output_dir / "packages" / f"{ticker}_evidence.md"
                write_json(json_path, package)
                write_text(md_path, render_package_markdown(package, score))
                packages.append(package)

                for source in package.get("source_references", []):
                    source_reference_counts[source.get("source_provider", "unknown")] += 1
                for section in ["positive_evidence", "negative_evidence", "neutral_evidence"]:
                    for item in package.get(section, []):
                        evidence_count_by_type[item.get("evidence_type", "unknown")] += 1
                        evidence_count_by_category[section] += 1
                missing_data_summary["total_missing_items"] += len(package.get("missing_data", []))
                for item in package.get("missing_data", []):
                    missing_data_summary[item.get("reason", "unknown")] += 1
                for error in validation_errors:
                    validation_error_summary[error] += 1

                if validation_errors:
                    errors.append(
                        {
                            "ticker": ticker,
                            "error_state": "validation_error",
                            "validation_errors": validation_errors,
                            "missing_sources": missing_data.get("missing_source_references", []),
                            "banned_language_hits": [],
                            "data_quality": package.get("data_quality"),
                            "notes": ["Evidence package was written for debugging with audit_status=failed."],
                        }
                    )
                warnings.extend(validation_warnings)
                ticker_level_status[ticker] = {
                    "audit_status": package["audit_status"],
                    "validation_errors": validation_errors,
                    "warnings": validation_warnings,
                    "positive_evidence_count": len(package["positive_evidence"]),
                    "negative_evidence_count": len(package["negative_evidence"]),
                    "neutral_evidence_count": len(package["neutral_evidence"]),
                    "missing_data_count": len(package["missing_data"]),
                    "internal_evidence_items": len(internal_items),
                }
                index_packages.append(
                    {
                        "ticker": ticker,
                        "company_id": package["company_id"],
                        "score_id": package["linked_score_id"],
                        "evidence_package_id": package["id"],
                        "json_path": str(json_path),
                        "markdown_path": str(md_path),
                        "audit_status": package["audit_status"],
                        "confidence": package["confidence"],
                        "positive_evidence_count": len(package["positive_evidence"]),
                        "negative_evidence_count": len(package["negative_evidence"]),
                        "missing_data_count": len(package["missing_data"]),
                    }
                )
            except Exception as exc:  # pragma: no cover - covered by structured-error behavior tests indirectly.
                errors.append(
                    {
                        "ticker": ticker,
                        "error_state": type(exc).__name__,
                        "validation_errors": [],
                        "missing_sources": [],
                        "banned_language_hits": [],
                        "data_quality": build_data_quality(generated_at=self.generated_at, quality_status="invalid", confidence=0.0),
                        "notes": [str(exc)],
                    }
                )
                ticker_level_status[ticker] = {"audit_status": "failed", "errors": [str(exc)]}

        index = {
            "generated_at": self.generated_at,
            "evidence_version": self.config["evidence_version"],
            "total_packages": len(packages),
            "packages": index_packages,
        }
        summary = self._build_summary(
            total_tickers=len(selected_scores),
            packages_created=len(packages),
            packages_failed=len(errors),
            evidence_count_by_type=dict(evidence_count_by_type),
            missing_data_summary=dict(missing_data_summary),
            validation_error_summary=dict(validation_error_summary),
            warnings=warnings,
            errors=errors,
        )
        output_paths = self._write_outputs(index, summary, errors)

        audit_record = EvidenceAuditRecord(
            evidence_version=self.config["evidence_version"],
            generated_at=self.generated_at,
            config_hash=stable_hash(self.config),
            score_file_hash=file_hash(resolve_path(self.config["score_file"])),
            signal_file_hash=file_hash(resolve_path(self.config["signal_file"])),
            universe_file_hash=file_hash(resolve_path(self.config["universe_file"])),
            total_tickers_requested=len(selected_scores),
            packages_created=len(packages),
            packages_failed=len(errors),
            evidence_count_by_type=dict(evidence_count_by_type),
            evidence_count_by_category=dict(evidence_count_by_category),
            missing_data_summary=dict(missing_data_summary),
            source_reference_summary={"by_provider": dict(source_reference_counts)},
            validation_error_summary=dict(validation_error_summary),
            banned_language_check_summary={"hits": dict(banned_language_hits), "passed": not banned_language_hits},
            ticker_level_status=ticker_level_status,
            warnings=warnings,
            errors=errors,
        )
        audit_path = write_audit_file(audit_record, self.output_dir)
        output_paths["audit"] = str(audit_path)

        return EvidenceBuildResult(
            generated_at=self.generated_at,
            evidence_version=self.config["evidence_version"],
            total_tickers=len(selected_scores),
            packages_created=len(packages),
            packages_failed=len(errors),
            evidence_packages=packages,
            errors=errors,
            warnings=warnings,
            audit_path=str(audit_path),
            output_paths=output_paths,
        )

    def _load_records(self, config_key: str) -> list[dict[str, Any]]:
        data = read_json(resolve_path(self.config[config_key]))
        if isinstance(data, dict) and "scores" in data:
            return data["scores"]
        if isinstance(data, dict) and "signals" in data:
            return data["signals"]
        if isinstance(data, dict) and "records" in data:
            return data["records"]
        return data

    def _select_scores(self, scores: list[dict[str, Any]], top_scores: list[dict[str, Any]]) -> list[dict[str, Any]]:
        scope = self.config.get("build_scope", "all_scored")
        if scope == "top_n":
            return top_scores[: int(self.config.get("top_n", 50))]
        if scope == "tickers":
            requested = set(self.config.get("tickers", []))
            return [score for score in scores if score.get("ticker") in requested]
        return scores

    def _group_signals(self, signals: list[dict[str, Any]]) -> dict[str, dict[str, dict[str, Any]]]:
        grouped: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
        for signal in signals:
            grouped[signal["ticker"]][signal["signal_name"]] = signal
        return grouped

    def _build_package(
        self, bundle: EvidenceInputBundle
    ) -> tuple[dict[str, Any], list[EvidenceItem], list[str], list[str], dict[str, Any]]:
        internal_items: list[EvidenceItem] = []
        missing_source_keys: list[str] = []
        for collector in COLLECTORS:
            collected = collector.collect(bundle, self.claim_builder, self.linker, self.generated_at)
            internal_items.extend(collected)
            for item in collected:
                if item.source_reference and str(item.source_reference.get("source_id", "")).startswith("missing_source_"):
                    missing_source_keys.append(item.signal_name or item.score_component or item.evidence_id)

        missing_data, missing_summary = missing_data_collector.collect(bundle, missing_source_keys)
        package = self._package_from_items(bundle, internal_items, missing_data, missing_summary.to_dict())
        validation = self.validator.validate(package)
        if validation.errors:
            package["audit_status"] = "failed"
            package["data_quality"] = build_data_quality(
                generated_at=self.generated_at,
                quality_status="invalid",
                confidence=min(package["confidence"], 0.35),
                validation_errors=validation.errors,
                warnings=validation.warnings,
                missing_fields=[item["field"] for item in missing_data],
            )
        return package, internal_items, validation.errors, validation.warnings, missing_summary.to_dict()

    def _package_from_items(
        self,
        bundle: EvidenceInputBundle,
        internal_items: list[EvidenceItem],
        missing_data: list[dict[str, str]],
        missing_summary: dict[str, Any],
    ) -> dict[str, Any]:
        positive = self._balanced_limit(
            [item for item in internal_items if item.evidence_category == "positive"],
            int(self.config.get("max_positive_evidence_items", 10)),
        )
        negative = self._balanced_limit(
            [item for item in internal_items if item.evidence_category == "negative"],
            int(self.config.get("max_negative_evidence_items", 10)),
        )
        neutral = self._balanced_limit(
            [item for item in internal_items if item.evidence_category == "neutral"],
            int(self.config.get("max_neutral_evidence_items", 10)),
        )
        source_references = dedupe_source_references(
            self.linker.package_sources(bundle.score_record, bundle.signals_by_name)
            + [item.source_reference for item in internal_items if item.source_reference]
            + [build_source_reference(f"evidence_package_{bundle.ticker}", self.generated_at)]
        )
        package_id = f"evidence_package_{bundle.ticker}_{self.config['evidence_version'].replace('.', '_')}"
        package_source = build_source_reference(package_id, self.generated_at)
        confidence = float(bundle.score_record.get("confidence", 0.0))
        quality_status = "partial" if missing_data else "valid"
        raw_refs = self._raw_data_references(bundle.signals_by_name)
        score_refs = self._score_component_references(bundle.score_record, bundle.signals_by_name)
        notes = [
            "Evidence package generated from Phase 4 signals and Phase 5 score outputs.",
            "No live data was fetched by the evidence package generator.",
            "Evidence packages are research support artifacts, not investment advice.",
        ]
        if len(positive) < int(self.config.get("minimum_positive_evidence_items", 0)):
            notes.append("Positive evidence count is below configured minimum.")
        if len(negative) < int(self.config.get("minimum_negative_evidence_items", 0)):
            notes.append("Negative evidence count is below configured minimum.")

        return {
            "id": package_id,
            "schema_version": "1.0.0",
            "created_at": self.generated_at,
            "updated_at": self.generated_at,
            "company_id": bundle.company_id,
            "ticker": bundle.ticker,
            "generated_at": self.generated_at,
            "evidence_version": self.config["evidence_version"],
            "linked_score_id": bundle.score_record.get("id"),
            "positive_evidence": [item.to_schema() for item in positive],
            "negative_evidence": [item.to_schema() for item in negative],
            "neutral_evidence": [item.to_schema() for item in neutral],
            "missing_data": missing_data,
            "source_references": source_references,
            "raw_data_references": raw_refs,
            "derived_signal_ids": sorted(signal["id"] for signal in bundle.signals_by_name.values() if signal.get("id")),
            "score_component_references": score_refs,
            "confidence": confidence,
            "data_quality": build_data_quality(
                generated_at=self.generated_at,
                quality_status=quality_status,
                confidence=confidence,
                missing_fields=[item["field"] for item in missing_data],
            ),
            "audit_status": self.config.get("audit_status_default", "pending"),
            "source_provider": "alphahunter_evidence",
            "source_reference": package_source,
            "fetched_at": self.generated_at,
            "notes": notes + [f"missing_summary={missing_summary}"],
        }

    def _balanced_limit(self, items: list[EvidenceItem], max_items: int) -> list[EvidenceItem]:
        if max_items <= 0 or len(items) <= max_items:
            return items
        sorted_items = sorted(items, key=lambda item: item.relevance, reverse=True)
        selected: list[EvidenceItem] = []
        used_groups: set[str] = set()
        for item in sorted_items:
            group = self._item_group(item)
            if group not in used_groups:
                selected.append(item)
                used_groups.add(group)
            if len(selected) == max_items:
                return selected
        for item in sorted_items:
            if item not in selected:
                selected.append(item)
            if len(selected) == max_items:
                return selected
        return selected

    def _item_group(self, item: EvidenceItem) -> str:
        if item.score_component:
            return item.score_component
        parts = item.evidence_id.split("_")
        if len(parts) >= 3 and parts[0] == "evidence":
            return parts[2]
        if item.signal_name:
            return item.signal_name
        return item.evidence_id

    def _raw_data_references(self, signals_by_name: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
        refs: dict[tuple[str, str, str, str], dict[str, Any]] = {}
        for signal in signals_by_name.values():
            for source_input in signal.get("source_inputs", []):
                source_reference = source_input.get("source_reference")
                if not source_reference:
                    continue
                key = (
                    source_input.get("entity_type", "unknown"),
                    source_input.get("entity_id", "unknown"),
                    source_input.get("field", "unknown"),
                    source_reference.get("source_id", "unknown"),
                )
                refs[key] = {
                    "entity_type": key[0],
                    "entity_id": key[1],
                    "field": key[2],
                    "source_reference": source_reference,
                }
        return list(refs.values())

    def _score_component_references(
        self, score_record: dict[str, Any], signals_by_name: dict[str, dict[str, Any]]
    ) -> list[dict[str, Any]]:
        references = []
        for component in score_record.get("component_scores", []):
            signal_ids = [
                signals_by_name[name]["id"]
                for name in component.get("input_signals", [])
                if name in signals_by_name and signals_by_name[name].get("id")
            ]
            source = component.get("source_reference") or score_record.get("source_reference") or build_source_reference(
                f"missing_component_source_{component.get('component_name', 'unknown')}",
                self.generated_at,
                reliability_score=0.25,
            )
            references.append(
                {
                    "score_id": score_record["id"],
                    "component_name": component.get("component_name", "unknown"),
                    "signal_ids": signal_ids,
                    "source_reference": source,
                }
            )
        return references

    def _build_summary(
        self,
        *,
        total_tickers: int,
        packages_created: int,
        packages_failed: int,
        evidence_count_by_type: dict[str, int],
        missing_data_summary: dict[str, int],
        validation_error_summary: dict[str, int],
        warnings: list[str],
        errors: list[dict[str, Any]],
    ) -> dict[str, Any]:
        confidences = []
        audit_counts = Counter()
        for package_path in (self.output_dir / "packages").glob("*_evidence.json"):
            package = read_json(package_path)
            confidences.append(package.get("confidence", 0))
            audit_counts[package.get("audit_status", "unknown")] += 1
        return {
            "generated_at": self.generated_at,
            "evidence_version": self.config["evidence_version"],
            "total_tickers": total_tickers,
            "packages_created": packages_created,
            "packages_failed": packages_failed,
            "average_evidence_confidence": sum(confidences) / len(confidences) if confidences else 0,
            "audit_status_counts": dict(audit_counts),
            "evidence_count_by_type": evidence_count_by_type,
            "missing_data_summary": missing_data_summary,
            "validation_error_summary": validation_error_summary,
            "warnings": sorted(set(warnings)),
            "errors": errors,
        }

    def _write_outputs(self, index: dict[str, Any], summary: dict[str, Any], errors: list[dict[str, Any]]) -> dict[str, str]:
        index_path = write_json(self.output_dir / "latest_evidence_index.json", index)
        summary_path = write_json(self.output_dir / "latest_evidence_summary.json", summary)
        errors_path = write_json(self.output_dir / "latest_evidence_errors.json", errors)
        summary_md_path = write_text(self.output_dir / "latest_evidence_summary.md", render_summary_markdown(index, summary))
        return {
            "index": str(index_path),
            "summary": str(summary_path),
            "errors": str(errors_path),
            "summary_markdown": str(summary_md_path),
        }


def build_evidence_packages(
    config_path: str | Path = DEFAULT_EVIDENCE_CONFIG_PATH,
    output_dir: str | Path = DEFAULT_OUTPUT_DIR,
    generated_at: str | None = None,
) -> EvidenceBuildResult:
    return EvidenceBuilder(config_path=config_path, output_dir=output_dir, generated_at=generated_at).build()
