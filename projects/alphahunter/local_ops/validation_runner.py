"""Final local validation runner for Qavorel."""

from __future__ import annotations

import argparse
import os
from typing import Any, Callable, Optional

from projects.alphahunter.branding.brand import PRODUCT_BRAND, brand_metadata, brand_text

from ._common import default_command_runner, ensure_output_dir, python_command, status_from_errors, utc_now, write_json, write_markdown
from .command_check import check_commands
from .config_audit import run_config_audit
from .email_check import check_email_setup
from .production_summary import generate_production_summary
from .provider_check import check_provider_setup
from .report_check import check_reports
from .runbook_generator import generate_runbooks
from .setup_check import run_setup_check


CommandRunner = Callable[[list[str], int, Optional[dict[str, str]]], dict[str, Any]]


def run_validation(
    *,
    quick: bool = False,
    full: bool = False,
    skip_tests: bool = False,
    skip_scanner: bool = False,
    send_test_email: bool = False,
    with_directional_signals: bool = False,
    runner: CommandRunner = default_command_runner,
) -> dict[str, Any]:
    warnings: list[str] = []
    errors: list[str] = []
    steps: dict[str, Any] = {}
    steps["setup_check"] = run_setup_check()
    steps["config_audit"] = run_config_audit(write_outputs=True)
    steps["provider_check"] = check_provider_setup()
    steps["email_check"] = check_email_setup()
    steps["command_check"] = check_commands(run_expensive=False, runner=runner)

    if not skip_tests and (full or not quick):
        steps["tests"] = runner(
            python_command("-m", "pytest", "projects/alphahunter/nightly/tests", "projects/alphahunter/automation/tests", "projects/alphahunter/ops/tests", "projects/alphahunter/local_ops/tests", "-q"),
            240,
            None,
        )
    else:
        steps["tests"] = {"success": True, "skipped": True}

    env = os.environ.copy()
    if with_directional_signals:
        env["ALPHAHUNTER_DIRECTIONAL_SIGNALS"] = "true"

    if full and not skip_scanner:
        scanner_cmd = python_command("-m", "projects.alphahunter.nightly.run")
        if with_directional_signals:
            scanner_cmd.append("--directional-signals")
        steps["scanner_run"] = runner(scanner_cmd, 1800, env)
    else:
        steps["scanner_run"] = {"success": True, "skipped": True}

    if full:
        preview_cmd = python_command("-m", "projects.alphahunter.automation.run_premarket", "--preview-digest")
        if with_directional_signals:
            preview_cmd.extend(["--directional-signals", "--include-directional-signals-in-email"])
        steps["digest_preview"] = runner(preview_cmd, 300, env)
        steps["health_check"] = runner(python_command("-m", "projects.alphahunter.automation.run_premarket", "--health-check-only"), 300, env)
        if send_test_email:
            steps["test_email"] = runner(python_command("-m", "projects.alphahunter.automation.run_premarket", "--send-digest-test"), 300, env)
    else:
        steps["digest_preview"] = {"success": True, "skipped": True}
        steps["health_check"] = {"success": True, "skipped": True}
        steps["test_email"] = {"success": True, "skipped": True}

    steps["report_check"] = check_reports(directional_signals_enabled=with_directional_signals)
    steps["runbook_generator"] = generate_runbooks()
    steps["production_summary"] = generate_production_summary(write_outputs=True)

    for name, step in steps.items():
        if isinstance(step, dict):
            warnings.extend(f"{name}: {warning}" for warning in step.get("warnings", []))
            errors.extend(f"{name}: {error}" for error in step.get("errors", []))
            if step.get("success") is False:
                errors.append(f"{name}: command failed")
            if step.get("status") == "failed":
                errors.append(f"{name}: failed")

    status = status_from_errors(warnings, errors)
    payload = {
        **brand_metadata(),
        "generated_at": utc_now(),
        "status": status,
        "mode": "full" if full else "quick" if quick else "default",
        "send_test_email": bool(send_test_email),
        "with_directional_signals": bool(with_directional_signals),
        "steps": steps,
        "warnings": warnings,
        "errors": errors,
    }
    output_dir = ensure_output_dir()
    write_json(output_dir / "latest_validation_report.json", payload)
    write_markdown(output_dir / "latest_validation_report.md", render_validation_markdown(payload))
    return payload


def render_validation_markdown(payload: dict[str, Any]) -> str:
    lines = [
        f"# {PRODUCT_BRAND} Local Validation Report",
        "",
        f"- Generated at: {payload.get('generated_at')}",
        f"- Status: {payload.get('status')}",
        f"- Mode: {payload.get('mode')}",
        f"- Directional signals included: {payload.get('with_directional_signals')}",
        "",
        "## Steps",
        "",
    ]
    for name, step in payload.get("steps", {}).items():
        if isinstance(step, dict):
            step_status = step.get("status") or ("passed" if step.get("success") else "failed" if step.get("success") is False else "unknown")
            if step.get("skipped"):
                step_status = "skipped"
            lines.append(f"- {name}: {step_status}")
    lines.extend(["", "## Warnings", ""])
    lines.extend([f"- {warning}" for warning in payload.get("warnings", [])[:40]] or ["- None"])
    lines.extend(["", "## Errors", ""])
    lines.extend([f"- {error}" for error in payload.get("errors", [])[:40]] or ["- None"])
    return brand_text("\n".join(lines) + "\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=f"Run {PRODUCT_BRAND} final local validation.")
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--skip-tests", action="store_true")
    parser.add_argument("--skip-scanner", action="store_true")
    parser.add_argument("--send-test-email", action="store_true")
    parser.add_argument("--with-directional-signals", action="store_true")
    args = parser.parse_args(argv)
    result = run_validation(
        quick=args.quick,
        full=args.full,
        skip_tests=args.skip_tests,
        skip_scanner=args.skip_scanner,
        send_test_email=args.send_test_email,
        with_directional_signals=args.with_directional_signals,
    )
    print(f"{PRODUCT_BRAND} validation status: {result['status']}")
    print("Report: projects/alphahunter/output/local_ops/latest_validation_report.md")
    return 0 if result["status"] in {"passed", "passed_with_warnings"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
