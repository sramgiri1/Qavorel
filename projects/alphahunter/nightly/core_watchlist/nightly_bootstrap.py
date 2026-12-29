"""Bootstrap or refresh S&P nightly inputs, fetching provider data when needed."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from ..config import resolve_path
from ..directional_signals.signal_integration import run_directional_signals
from ..emerging_leaders.emerging_universe import load_emerging_context
from ..freshness.analysis_freshness import write_analysis_freshness
from ..research_plans.research_plan_integration import run_research_plans
from ..technical_indicators.technical_integration import run_technical_indicators
from .analysis_universe import DEFAULT_ANALYSIS_CAP, write_analysis_universe
from .core_watchlist_config import load_core_watchlist_config
from .core_watchlist_integration import run_core_watchlist
from .provider_refresh import refresh_universe_provider_data
from .watchlist_controls import load_watchlist_controls

REQUIRED_INPUTS = {
    "core_watchlist": "projects/alphahunter/output/nightly/core_watchlist/latest_core_watchlist.json",
    "directional_signals": "projects/alphahunter/output/nightly/directional_signals/latest_directional_signals.json",
    "technical_signals": "projects/alphahunter/output/nightly/technical_indicators/latest_technical_signals.json",
    "research_plans": "projects/alphahunter/output/nightly/research_plans/latest_research_plans.json",
}

ACTIONABLE_HINT = (
    "S&P nightly inputs could not be built from provider data. Check network access and provider cache under "
    "projects/alphahunter/output/nightly/provider_cache, then rerun "
    "`python3 -m projects.alphahunter.nightly.run --nightly-sp500` or "
    "`python3 -m projects.alphahunter.nightly.run --core-watchlist --directional-signals "
    "--technical-indicators --research-plans`. If the S&P cache is missing, the bundled "
    "constituent list is used automatically; refresh it with --refresh-sp500-constituents "
    "when an FMP key is available. yfinance is used when no FMP key is set."
)


class NightlyBootstrapError(RuntimeError):
    """Raised when required S&P nightly inputs cannot be built from obtainable data."""


def trading_session_date() -> str:
    try:
        from ..replay_clock import utc_now

        return utc_now().astimezone(ZoneInfo("America/New_York")).date().isoformat()
    except Exception:
        return datetime.now(timezone.utc).date().isoformat()


def missing_nightly_inputs(paths: dict[str, str] | None = None) -> list[str]:
    mapping = paths or REQUIRED_INPUTS
    missing: list[str] = []
    for name, path_value in mapping.items():
        path = resolve_path(path_value)
        if not path.exists() or path.stat().st_size <= 2:
            missing.append(name)
    return missing


def _payload(path_value: str) -> dict[str, Any]:
    path = resolve_path(path_value)
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return payload if isinstance(payload, dict) else {}


def _generated_session_date(payload: dict[str, Any]) -> str | None:
    stamp = str(payload.get("generated_at") or payload.get("summary", {}).get("generated_at") or "")
    if not stamp:
        return None
    try:
        parsed = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        return parsed.astimezone(ZoneInfo("America/New_York")).date().isoformat()
    except Exception:
        return stamp[:10] if len(stamp) >= 10 else None


def watchlist_fingerprint(controls: dict[str, Any] | None) -> str:
    controls = controls or {}
    tickers = ",".join(sorted(str(item).upper() for item in (controls.get("watchlist") or [])))
    restricted = "1" if controls.get("watchlist_restricted") else "0"
    return f"{restricted}:{tickers}"


def stale_nightly_inputs(
    paths: dict[str, str] | None = None,
    *,
    watchlist_restricted_run: bool = False,
    watchlist_fingerprint_value: str | None = None,
) -> list[str]:
    mapping = paths or REQUIRED_INPUTS
    session = trading_session_date()
    stale: list[str] = []
    expected = watchlist_fingerprint_value
    for name, path_value in mapping.items():
        payload = _payload(path_value)
        if not payload:
            stale.append(name)
            continue
        generated = _generated_session_date(payload)
        if generated != session:
            stale.append(name)
            continue
        recorded = payload.get("watchlist_fingerprint") or watchlist_fingerprint(payload.get("watchlist_controls") if isinstance(payload.get("watchlist_controls"), dict) else {})
        if expected is not None and recorded != expected:
            stale.append(name)
            continue
        if name == "core_watchlist":
            selected = payload.get("selected") if isinstance(payload.get("selected"), list) else []
            summary = payload.get("summary") if isinstance(payload.get("summary"), dict) else {}
            selected_count = int(summary.get("selected_count") or len(selected) or 0)
            restricted = bool((payload.get("watchlist_controls") or {}).get("watchlist_restricted"))
            if selected_count <= 0:
                stale.append(name)
            elif restricted and not watchlist_restricted_run:
                stale.append(name)
    return stale


def _stamp_watchlist(path_value: str, controls: dict[str, Any]) -> None:
    path = resolve_path(path_value)
    payload = _payload(path_value)
    if not payload:
        return
    payload["watchlist_controls"] = {
        "watchlist": list(controls.get("watchlist") or []),
        "watchlist_restricted": bool(controls.get("watchlist_restricted")),
    }
    payload["watchlist_fingerprint"] = watchlist_fingerprint(controls)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def bootstrap_sp500_nightly_inputs(
    *,
    core_config_path: str | Path | None = None,
    paths: dict[str, str] | None = None,
    force: bool = False,
    provider_mode: str = "cache-first",
    watchlist: str | list[str] | None = None,
    watchlist_file: str | Path | None = None,
    fetch_ticker=None,
    router=None,
    skip_provider_refresh: bool = False,
) -> dict[str, Any]:
    mapping = paths or REQUIRED_INPUTS
    missing = missing_nightly_inputs(mapping)
    core_config = load_core_watchlist_config(core_config_path)
    if watchlist:
        core_config["watchlist"] = watchlist
    if watchlist_file:
        core_config["watchlist_file"] = str(watchlist_file)
    controls = load_watchlist_controls(core_config)
    restricted = bool(controls.get("watchlist_restricted"))
    fingerprint = watchlist_fingerprint(controls)
    stale = stale_nightly_inputs(mapping, watchlist_restricted_run=restricted, watchlist_fingerprint_value=fingerprint)
    rebuilt: list[str] = []
    errors: list[str] = []
    warnings: list[str] = []
    refresh_meta: dict[str, Any] = {}
    if not skip_provider_refresh:
        try:
            refresh_meta = refresh_universe_provider_data(
                core_config,
                provider_mode=provider_mode,
                fetch_ticker=fetch_ticker,
                router=router,
            )
            warnings.extend(refresh_meta.get("warnings") or [])
            if refresh_meta.get("coverage_status") == "failed":
                errors.append("; ".join(refresh_meta.get("warnings") or ["Provider refresh coverage is too low."]))
            elif refresh_meta.get("refreshed", 0) <= 0 and refresh_meta.get("failed_count", 0) > 0:
                errors.append("Provider refresh obtained no usable ticker data.")
        except Exception as exc:
            errors.append(f"provider refresh failed: {type(exc).__name__}: {exc}")
    core_payload: dict[str, Any] = {}
    analysis_needed = force or bool(stale) or bool(missing)
    if force or "core_watchlist" in missing or "core_watchlist" in stale:
        try:
            core_payload = run_core_watchlist(core_config_path, watchlist=watchlist, watchlist_file=watchlist_file)
            rebuilt.append("core_watchlist")
            selected = int((core_payload.get("summary") or {}).get("selected_count") or 0)
            output_path = resolve_path(mapping["core_watchlist"])
            if selected <= 0:
                if output_path.exists():
                    output_path.unlink()
                errors.append("Core watchlist rebuild produced 0 eligible names.")
            else:
                _stamp_watchlist(mapping["core_watchlist"], controls)
        except Exception as exc:
            errors.append(f"core_watchlist bootstrap failed: {type(exc).__name__}: {exc}")
    else:
        core_payload = _payload(mapping["core_watchlist"])
    try:
        emerging_config = {
            "input_files": {
                "core_watchlist_json": mapping["core_watchlist"],
                "provider_cache_dir": (core_config.get("input_files") or {}).get("provider_cache_dir"),
            },
            "universe": {"primary": "market", "include_existing_broad_universe": True},
            "watchlist": watchlist,
            "watchlist_file": str(watchlist_file) if watchlist_file else None,
        }
        context = load_emerging_context(emerging_config, universe="market")
        analysis_rows = list(core_payload.get("selected") or []) + list(context.get("core_rows") or [])
        write_analysis_universe(
            analysis_rows,
            cap=int(core_config.get("analysis_universe_cap") or DEFAULT_ANALYSIS_CAP),
            watchlist_controls={
                "watchlist": list(controls.get("watchlist") or []),
                "watchlist_restricted": restricted,
            },
        )
        rebuilt.append("analysis_universe")
    except Exception as exc:
        errors.append(f"analysis universe write failed: {type(exc).__name__}: {exc}")
    if analysis_needed or "directional_signals" in missing or "directional_signals" in stale:
        try:
            run_directional_signals(explicit_cli_opt_in=True)
            rebuilt.append("directional_signals")
            _stamp_watchlist(mapping["directional_signals"], controls)
        except Exception as exc:
            errors.append(f"directional_signals bootstrap failed: {type(exc).__name__}: {exc}")
    if analysis_needed or "technical_signals" in missing or "technical_signals" in stale:
        try:
            run_technical_indicators()
            rebuilt.append("technical_signals")
            _stamp_watchlist(mapping["technical_signals"], controls)
        except Exception as exc:
            errors.append(f"technical_signals bootstrap failed: {type(exc).__name__}: {exc}")
    try:
        write_analysis_freshness(cache_dir=(core_config.get("input_files") or {}).get("provider_cache_dir"))
        rebuilt.append("freshness")
    except Exception as exc:
        errors.append(f"freshness bootstrap failed: {type(exc).__name__}: {exc}")
    if analysis_needed or "research_plans" in missing or "research_plans" in stale:
        try:
            run_research_plans()
            rebuilt.append("research_plans")
            _stamp_watchlist(mapping["research_plans"], controls)
        except Exception as exc:
            errors.append(f"research_plans bootstrap failed: {type(exc).__name__}: {exc}")
    still_missing = missing_nightly_inputs(mapping)
    core_after = _payload(mapping["core_watchlist"])
    selected_after = int((core_after.get("summary") or {}).get("selected_count") or len(core_after.get("selected") or []) or 0)
    if selected_after <= 0:
        errors.append("Core watchlist is empty after refresh.")
    plans_after = _payload(mapping["research_plans"])
    cards = plans_after.get("cards") if isinstance(plans_after.get("cards"), list) else []
    valid_plans = [
        card
        for card in cards
        if isinstance(card, dict)
        and str(card.get("plan_status") or "") == "generated"
        and str(card.get("plan_geometry_status") or card.get("plan_validation_status") or "").lower() in {"valid", "valid_with_warnings"}
    ]
    if cards and not valid_plans:
        errors.append("All research plans failed; no tradeable setups were produced.")
    if still_missing or errors:
        detail = "; ".join(errors) if errors else "required files still missing"
        raise NightlyBootstrapError(f"{ACTIONABLE_HINT} Missing: {', '.join(still_missing) or 'none'}. {detail}")
    return {
        "bootstrapped": bool(rebuilt),
        "rebuilt": rebuilt,
        "missing_before": missing,
        "stale_before": stale,
        "provider_refresh": refresh_meta,
        "errors": errors,
        "warnings": warnings,
        "session_date": trading_session_date(),
        "watchlist_fingerprint": fingerprint,
    }
