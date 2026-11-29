"""Registry for Qavorel smart profiles."""

from __future__ import annotations

from .profile_defaults import profile_definitions
from .profile_types import SmartProfile


def get_profile(name: str) -> SmartProfile | None:
    return profile_definitions().get(str(name or "").strip())


def list_profiles() -> list[SmartProfile]:
    return list(profile_definitions().values())


def profile_names() -> list[str]:
    return sorted(profile_definitions())
