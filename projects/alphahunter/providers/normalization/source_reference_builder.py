"""Build Phase 1 source_reference objects for provider outputs."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def build_source_reference(
    *,
    provider_name: str,
    source_id: str,
    source_type: str,
    retrieved_at: str | None = None,
    source_url: str | None = None,
    document_id: str | None = None,
    filing_accession_number: str | None = None,
    published_at: str | None = None,
    title: str | None = None,
    author: str | None = None,
    reliability_score: float = 0.9,
    notes: list[str] | None = None,
) -> dict[str, Any]:
    source_reference: dict[str, Any] = {
        "schema_version": "1.0.0",
        "source_id": source_id,
        "source_provider": provider_name,
        "source_type": source_type,
        "retrieved_at": retrieved_at or utc_now(),
        "reliability_score": reliability_score,
        "notes": notes or ["Mock fixture data for provider contract testing."],
    }
    optional_fields = {
        "source_url": source_url,
        "document_id": document_id,
        "filing_accession_number": filing_accession_number,
        "published_at": published_at,
        "title": title,
        "author": author,
    }
    for field, value in optional_fields.items():
        if value is not None:
            source_reference[field] = value
    return source_reference
