"""Audit helpers for AlphaHunter evidence builds."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from evidence_io import DEFAULT_OUTPUT_DIR, ensure_output_dir, write_json
from evidence_types import EvidenceAuditRecord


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


def write_audit_file(record: EvidenceAuditRecord, output_dir: str | Path = DEFAULT_OUTPUT_DIR) -> Path:
    directory = ensure_output_dir(output_dir)
    return write_json(directory / f"audit_{audit_timestamp(record.generated_at)}.json", record.to_dict())

