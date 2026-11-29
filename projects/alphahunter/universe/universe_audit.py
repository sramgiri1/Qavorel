"""Audit file generation for universe builds."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from universe_io import DEFAULT_OUTPUT_DIR, ensure_output_dir, write_json
from universe_types import UniverseAuditRecord


def stable_hash(value: Any) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def file_hash(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(8192), b""):
            digest.update(chunk)
    return digest.hexdigest()


def audit_timestamp(generated_at: str) -> str:
    return generated_at.replace(":", "").replace("-", "").replace("Z", "Z")


def build_audit_record(
    *,
    universe_name: str,
    generated_at: str,
    config_used: dict[str, Any],
    seed_file_path: str | Path,
    provider_name: str,
    provider_status_summary: dict[str, int],
    total_candidates: int,
    included_count: int,
    excluded_count: int,
    inclusion_summary: dict[str, int],
    exclusion_summary: dict[str, int],
    filter_results_by_ticker: dict[str, list[dict[str, Any]]],
    source_references_by_ticker: dict[str, list[dict[str, Any]]],
    warnings: list[str],
    errors: list[str],
) -> UniverseAuditRecord:
    return UniverseAuditRecord(
        universe_name=universe_name,
        generated_at=generated_at,
        config_hash=stable_hash(config_used),
        seed_file_hash=file_hash(seed_file_path),
        provider_name=provider_name,
        provider_status_summary=provider_status_summary,
        total_candidates=total_candidates,
        included_count=included_count,
        excluded_count=excluded_count,
        inclusion_summary=inclusion_summary,
        exclusion_summary=exclusion_summary,
        filter_results_by_ticker=filter_results_by_ticker,
        source_references_by_ticker=source_references_by_ticker,
        warnings=warnings,
        errors=errors,
    )


def write_audit_file(
    audit_record: UniverseAuditRecord,
    *,
    output_dir: str | Path = DEFAULT_OUTPUT_DIR,
) -> Path:
    directory = ensure_output_dir(output_dir)
    path = directory / f"audit_{audit_timestamp(audit_record.generated_at)}.json"
    return write_json(path, audit_record.to_dict())
