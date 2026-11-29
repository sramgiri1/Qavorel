"""Integration helpers for trading workflows."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .execution_candidate_loader import load_execution_candidates_from_digest


def load_digest_candidates(path: str | Path, selected_sections: set[str], *, selection_mode: str) -> list[dict[str, Any]]:
    return load_execution_candidates_from_digest(path, selected_sections, selection_mode=selection_mode)
