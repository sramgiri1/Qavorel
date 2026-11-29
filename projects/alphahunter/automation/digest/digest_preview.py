"""Digest preview helper."""

from __future__ import annotations

from pathlib import Path

from .digest_builder import build_digest


def render_digest_preview(config_path: str | Path | None = None) -> dict[str, object]:
    result = build_digest(config_path, preview=True)
    if result.preview_path:
        print(f"Digest preview: {result.preview_path}")
    return result.to_dict()
