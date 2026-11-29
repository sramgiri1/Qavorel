"""Audit helpers for AlphaHunter research agents."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from agent_io import DEFAULT_OUTPUT_DIR, ensure_output_dirs, write_json
from agent_types import AgentAuditRecord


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
    return generated_at.replace("-", "").replace(":", "").replace("Z", "Z")


def write_audit_file(record: AgentAuditRecord, output_dir: str | Path = DEFAULT_OUTPUT_DIR) -> Path:
    directory = ensure_output_dirs(output_dir)
    return write_json(directory / f"audit_{audit_timestamp(record.generated_at)}.json", record.to_dict())
