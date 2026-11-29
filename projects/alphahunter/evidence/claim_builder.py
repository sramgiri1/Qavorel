"""Deterministic claim builder for AlphaHunter evidence packages."""

from __future__ import annotations

from typing import Any

from evidence_config import load_claim_templates, load_evidence_rules
from evidence_exceptions import EvidenceClaimError


class ClaimBuilder:
    def __init__(self, templates: dict[str, str] | None = None, banned_terms: list[str] | None = None) -> None:
        self.templates = templates or load_claim_templates()
        self.banned_terms = [term.lower() for term in (banned_terms or load_evidence_rules()["banned_terms"])]

    def build(self, template_name: str, **values: Any) -> str:
        if template_name not in self.templates:
            raise EvidenceClaimError(f"Unsupported claim template: {template_name}")
        formatted_values = {key: self.format_value(value) for key, value in values.items()}
        claim = self.templates[template_name].format(**formatted_values)
        hits = self.banned_language_hits(claim)
        if hits:
            raise EvidenceClaimError(f"Claim contains banned recommendation language: {hits}")
        return claim

    def format_value(self, value: Any) -> str:
        if isinstance(value, bool):
            return "true" if value else "false"
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            if -1 <= value <= 1:
                return f"{value * 100:.1f}%"
            return f"{value:.2f}"
        if value is None:
            return "unavailable"
        return str(value)

    def banned_language_hits(self, text: str) -> list[str]:
        lowered = text.lower()
        return [term for term in self.banned_terms if term in lowered]


def contains_banned_language(text: str) -> bool:
    return bool(ClaimBuilder().banned_language_hits(text))

