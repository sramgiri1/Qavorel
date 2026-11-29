"""launchd support helpers for local Mac operation."""

from __future__ import annotations

from projects.alphahunter.automation.automation_config import resolve_path


def validate_launchd_template() -> dict[str, object]:
    path = resolve_path("projects/alphahunter/ops/config/launchd.example.plist")
    return {
        "status": "healthy" if path.exists() else "failed",
        "template_path": str(path),
        "template_exists": path.exists(),
        "warnings": [],
        "errors": [] if path.exists() else ["launchd template missing"],
    }
