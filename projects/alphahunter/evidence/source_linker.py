"""Link evidence claims to signal, score, and source references."""

from __future__ import annotations

from typing import Any

from evidence_types import SourceLinkResult, build_source_reference


def dedupe_source_references(references: list[dict[str, Any]]) -> list[dict[str, Any]]:
    deduped: dict[str, dict[str, Any]] = {}
    for reference in references:
        if isinstance(reference, dict) and reference.get("source_id"):
            deduped[reference["source_id"]] = reference
    return list(deduped.values())


class SourceLinker:
    def __init__(self, generated_at: str) -> None:
        self.generated_at = generated_at

    def find_signal(self, signals_by_name: dict[str, dict[str, Any]], signal_name: str) -> dict[str, Any] | None:
        return signals_by_name.get(signal_name)

    def link_signal(self, signals_by_name: dict[str, dict[str, Any]], signal_name: str) -> SourceLinkResult:
        signal = self.find_signal(signals_by_name, signal_name)
        if signal is None:
            fallback = self.fallback_reference(signal_name)
            return SourceLinkResult(
                [fallback],
                fallback,
                [signal_name],
                [f"Signal not found: {signal_name}"],
            )
        references = []
        for source_input in signal.get("source_inputs", []):
            if source_input.get("source_reference"):
                references.append(source_input["source_reference"])
        if signal.get("source_reference"):
            references.append(signal["source_reference"])
        references = dedupe_source_references(references)
        if references:
            return SourceLinkResult(references, references[0], [], [])
        fallback = self.fallback_reference(signal_name)
        return SourceLinkResult(
            [fallback],
            fallback,
            [signal_name],
            [f"No source_reference found for signal: {signal_name}"],
        )

    def link_score(self, score_record: dict[str, Any], component_name: str | None = None) -> SourceLinkResult:
        references = []
        if component_name:
            for component in score_record.get("component_scores", []):
                if component.get("component_name") == component_name and component.get("source_reference"):
                    references.append(component["source_reference"])
        if score_record.get("source_reference"):
            references.append(score_record["source_reference"])
        references = dedupe_source_references(references)
        if references:
            return SourceLinkResult(references, references[0], [], [])
        fallback = self.fallback_reference(score_record.get("id", "score"))
        return SourceLinkResult([fallback], fallback, ["score.source_reference"], ["Score source_reference missing."])

    def package_sources(self, score_record: dict[str, Any], signals_by_name: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
        references = []
        if score_record.get("source_reference"):
            references.append(score_record["source_reference"])
        for component in score_record.get("component_scores", []):
            if component.get("source_reference"):
                references.append(component["source_reference"])
        for signal in signals_by_name.values():
            if signal.get("source_reference"):
                references.append(signal["source_reference"])
            for source_input in signal.get("source_inputs", []):
                if source_input.get("source_reference"):
                    references.append(source_input["source_reference"])
        return dedupe_source_references(references)

    def fallback_reference(self, name: str) -> dict[str, Any]:
        return build_source_reference(
            f"missing_source_{name}_{self.generated_at.replace(':', '').replace('-', '')}",
            self.generated_at,
            reliability_score=0.25,
        )
