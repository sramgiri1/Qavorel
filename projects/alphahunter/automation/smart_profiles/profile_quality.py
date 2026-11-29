"""Quality helpers for smart profile resolution."""

from __future__ import annotations

from .profile_types import SmartProfileResolution


def profile_quality_status(resolution: SmartProfileResolution) -> str:
    return "failed" if resolution.errors else "passed"
