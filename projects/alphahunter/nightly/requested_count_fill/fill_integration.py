"""Digest integration for requested-count fill."""

from __future__ import annotations

from typing import Any

from projects.alphahunter.automation.digest.digest_types import DigestSection

from .fill_engine import run_fill_engine


def apply_requested_count_fill(config: dict[str, Any], bundle: Any, sections: list[DigestSection], *, run_id: str | None = None) -> dict[str, Any]:
    result = run_fill_engine(config, bundle, sections, run_id=run_id)
    payload = result.to_dict()
    config["_requested_count_fill_result"] = payload
    return payload
