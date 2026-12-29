"""Bootstrap missing S&P nightly inputs or fail with an actionable error."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..config import resolve_path
from ..directional_signals.signal_integration import run_directional_signals
from ..research_plans.research_plan_integration import run_research_plans
from ..technical_indicators.technical_integration import run_technical_indicators
from .core_watchlist_integration import run_core_watchlist

REQUIRED_INPUTS = {
    "core_watchlist": "projects/alphahunter/output/nightly/core_watchlist/latest_core_watchlist.json",
    "directional_signals": "projects/alphahunter/output/nightly/directional_signals/latest_directional_signals.json",
    "technical_signals": "projects/alphahunter/output/nightly/technical_indicators/latest_technical_signals.json",
    "research_plans": "projects/alphahunter/output/nightly/research_plans/latest_research_plans.json",
}

ACTIONABLE_HINT = (
    "S&P nightly inputs are missing or empty. Populate local provider cache under "
    "projects/alphahunter/output/nightly/provider_cache, then rerun "
    "`python3 -m projects.alphahunter.nightly.run --core-watchlist --directional-signals "
    "--technical-indicators --research-plans`. If the S&P cache is missing, the bundled "
    "constituent list is used automatically; refresh it with --refresh-sp500-constituents "
    "when an FMP key is available."
)


class NightlyBootstrapError(RuntimeError):
    """Raised when required S&P nightly inputs cannot be built from local data."""


def missing_nightly_inputs(paths: dict[str, str] | None = None) -> list[str]:
    mapping = paths or REQUIRED_INPUTS
    missing: list[str] = []
    for name, path_value in mapping.items():
        path = resolve_path(path_value)
        if not path.exists() or path.stat().st_size <= 2:
            missing.append(name)
    return missing


def bootstrap_sp500_nightly_inputs(
    *,
    core_config_path: str | Path | None = None,
    paths: dict[str, str] | None = None,
    force: bool = False,
) -> dict[str, Any]:
    mapping = paths or REQUIRED_INPUTS
    missing = missing_nightly_inputs(mapping)
    rebuilt: list[str] = []
    errors: list[str] = []
    if force or "core_watchlist" in missing:
        try:
            result = run_core_watchlist(core_config_path)
            rebuilt.append("core_watchlist")
            selected = int((result.get("summary") or {}).get("selected_count") or 0)
            if selected <= 0:
                errors.append("Core watchlist bootstrap produced 0 eligible names.")
        except Exception as exc:
            errors.append(f"core_watchlist bootstrap failed: {type(exc).__name__}: {exc}")
    if force or "directional_signals" in missing:
        try:
            run_directional_signals(explicit_cli_opt_in=True)
            rebuilt.append("directional_signals")
        except Exception as exc:
            errors.append(f"directional_signals bootstrap failed: {type(exc).__name__}: {exc}")
    if force or "technical_signals" in missing:
        try:
            run_technical_indicators()
            rebuilt.append("technical_signals")
        except Exception as exc:
            errors.append(f"technical_signals bootstrap failed: {type(exc).__name__}: {exc}")
    if force or "research_plans" in missing:
        try:
            run_research_plans()
            rebuilt.append("research_plans")
        except Exception as exc:
            errors.append(f"research_plans bootstrap failed: {type(exc).__name__}: {exc}")
    still_missing = missing_nightly_inputs(mapping)
    if still_missing or errors:
        detail = "; ".join(errors) if errors else "required files still missing"
        raise NightlyBootstrapError(f"{ACTIONABLE_HINT} Missing: {', '.join(still_missing) or 'none'}. {detail}")
    return {"bootstrapped": bool(rebuilt), "rebuilt": rebuilt, "missing_before": missing, "errors": errors}
