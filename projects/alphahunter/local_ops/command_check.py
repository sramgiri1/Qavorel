"""Validate AlphaHunter local commands without sending email."""

from __future__ import annotations

from typing import Any, Callable, Optional

from ._common import default_command_runner, python_command, status_from_errors, utc_now


CommandRunner = Callable[[list[str], int, Optional[dict[str, str]]], dict[str, Any]]


HELP_COMMANDS = {
    "nightly_help": python_command("-m", "projects.alphahunter.nightly.run", "--help"),
    "premarket_help": python_command("-m", "projects.alphahunter.automation.run_premarket", "--help"),
}

EXPENSIVE_COMMANDS = {
    "health_check_only": python_command("-m", "projects.alphahunter.automation.run_premarket", "--health-check-only"),
    "preview_digest": python_command("-m", "projects.alphahunter.automation.run_premarket", "--preview-digest"),
    "backtest_only": python_command("-m", "projects.alphahunter.nightly.run", "--backtest-only"),
    "signals_only": python_command("-m", "projects.alphahunter.nightly.run", "--signals-only", "--directional-signals"),
}


def check_commands(*, run_expensive: bool = False, runner: CommandRunner = default_command_runner) -> dict[str, Any]:
    warnings: list[str] = []
    errors: list[str] = []
    commands = dict(HELP_COMMANDS)
    if run_expensive:
        commands.update(EXPENSIVE_COMMANDS)
    results = {}
    for name, command in commands.items():
        result = runner(command, 180, None)
        results[name] = result
        if not result.get("success"):
            errors.append(f"command failed: {name}")
    skipped = sorted(set(EXPENSIVE_COMMANDS) - set(commands))
    if skipped:
        warnings.append(f"expensive command checks skipped: {', '.join(skipped)}")
    return {
        "generated_at": utc_now(),
        "status": status_from_errors(warnings, errors),
        "commands": results,
        "skipped_commands": skipped,
        "warnings": warnings,
        "errors": errors,
    }
