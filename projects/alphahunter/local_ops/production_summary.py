"""Production readiness summary for local Qavorel use."""

from __future__ import annotations

from typing import Any

from projects.alphahunter.branding.brand import PRODUCT_BRAND, brand_metadata, brand_text
from projects.alphahunter.branding.brand_migration import env_bool

from ._common import ensure_output_dir, status_from_errors, utc_now, write_json, write_markdown
from .config_audit import run_config_audit
from .cron_check import check_cron_setup
from .email_check import check_email_setup
from .launchd_check import check_launchd_setup
from .provider_check import check_provider_setup
from .report_check import check_reports
from .setup_check import run_setup_check


def generate_production_summary(*, write_outputs: bool = True) -> dict[str, Any]:
    setup = run_setup_check()
    config = run_config_audit(write_outputs=False)
    provider = check_provider_setup()
    email = check_email_setup()
    reports = check_reports()
    cron = check_cron_setup()
    launchd = check_launchd_setup()
    sections = {
        "setup": setup,
        "config": config,
        "provider": provider,
        "email": email,
        "reports": reports,
        "cron": cron,
        "launchd": launchd,
    }
    warnings = []
    errors = []
    for name, section in sections.items():
        warnings.extend(f"{name}: {warning}" for warning in section.get("warnings", []))
        errors.extend(f"{name}: {error}" for error in section.get("errors", []))
    readiness = "not_ready" if errors else "ready_with_warnings" if warnings else "ready"
    directional_status = "enabled" if env_bool("ALPHAHUNTER_DIRECTIONAL_SIGNALS", default=False) else "disabled"
    payload = {
        **brand_metadata(),
        "generated_at": utc_now(),
        "status": readiness,
        "readiness_status": readiness,
        "required_configs_status": config.get("status"),
        "env_status": setup.get("env_presence", {}),
        "provider_status": provider.get("status"),
        "email_status": email.get("status"),
        "report_status": reports.get("status"),
        "cron_status": cron.get("status"),
        "launchd_status": launchd.get("status"),
        "directional_signals_status": directional_status,
        "manual_action_items": _manual_actions(warnings, errors),
        "next_recommended_command": "scripts/alphahunter_validate.sh --full" if readiness != "ready" else "python3 -m projects.alphahunter.automation.run_premarket --force",
        "warnings": warnings,
        "errors": errors,
    }
    if write_outputs:
        output_dir = ensure_output_dir()
        write_json(output_dir / "production_readiness_summary.json", payload)
        write_markdown(output_dir / "production_readiness_summary.md", render_production_summary_markdown(payload))
    return payload


def render_production_summary_markdown(payload: dict[str, Any]) -> str:
    lines = [
        f"# {PRODUCT_BRAND} Production Readiness Summary",
        "",
        f"- Generated at: {payload.get('generated_at')}",
        f"- Readiness status: {payload.get('readiness_status')}",
        f"- Provider status: {payload.get('provider_status')}",
        f"- Email status: {payload.get('email_status')}",
        f"- Report status: {payload.get('report_status')}",
        f"- Directional signals: {payload.get('directional_signals_status')}",
        f"- Next command: `{payload.get('next_recommended_command')}`",
        "",
        "## Manual Action Items",
        "",
    ]
    lines.extend([f"- {item}" for item in payload.get("manual_action_items", [])] or ["- None"])
    return brand_text("\n".join(lines) + "\n")


def _manual_actions(warnings: list[str], errors: list[str]) -> list[str]:
    return (errors + warnings)[:20]
