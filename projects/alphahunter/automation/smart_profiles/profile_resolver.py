"""Resolve smart profiles into normal run_premarket arguments."""

from __future__ import annotations

import json
import os
from argparse import Namespace
from pathlib import Path
from typing import Any

from .profile_registry import get_profile, profile_names
from .profile_safety import confirmation_missing, validate_profile_safety
from .profile_types import SmartProfileResolution


def load_dotenv_for_smart_profile(cwd: Path | None = None) -> list[str]:
    cwd = cwd or Path.cwd()
    project_root = Path(__file__).resolve().parents[4]
    candidates = [cwd / ".env", project_root / ".env"]
    loaded: list[str] = []
    for path in candidates:
        if not path.exists() or str(path) in loaded:
            continue
        for line in path.read_text(errors="ignore").splitlines():
            text = line.strip()
            if not text or text.startswith("#") or "=" not in text:
                continue
            key, value = text.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value
        loaded.append(str(path))
    return loaded


def resolve_smart_profile(args: Namespace, *, raw_argv: list[str] | None = None) -> SmartProfileResolution | None:
    name = str(getattr(args, "smart_profile", "") or "").strip()
    if not name:
        return None
    profile = get_profile(name)
    if profile is None:
        known = ", ".join(profile_names())
        raise SystemExit(f"Unknown smart profile '{name}'. Known profiles: {known}")
    load_dotenv_for_smart_profile()
    user_overrides = _parse_profile_overrides(getattr(args, "profile_override", None) or [])
    file_overrides = _load_profile_config(getattr(args, "profile_config", None), name)
    combined_overrides = {**file_overrides, **user_overrides}
    cli_overrides = _explicit_profile_flag_values(args, raw_argv, profile.expanded_flags)
    _apply_flags(args, profile.expanded_flags)
    _apply_flags(args, combined_overrides)
    _apply_flags(args, cli_overrides)
    effective_overrides = {**combined_overrides, **cli_overrides}
    warnings: list[str] = []
    errors: list[str] = []
    downgraded_to: str | None = None
    if profile.profile_name == "sandbox-5" and not bool(getattr(args, "confirm_sandbox_batch_place", False)):
        preview = get_profile("sandbox-preview-5")
        if preview:
            _apply_flags(args, preview.expanded_flags)
            profile = preview
            downgraded_to = "sandbox-preview-5"
            warnings.append("sandbox-5 confirmation missing; downgraded to sandbox-preview-5 and no sandbox orders will be placed.")
    elif profile.profile_name == "sell-all-sandbox" and not bool(getattr(args, "confirm_sandbox_sell", False)):
        args.sandbox_paper_sell_preview_only = True
        warnings.append("sell-all-sandbox confirmation missing; sell flow is preview-only.")
    missing = confirmation_missing(profile, args)
    explaining = bool(getattr(args, "explain_profile", False))
    dry_run = bool(getattr(args, "profile_dry_run", False))
    if profile.execution_mode == "production_preview" and missing and not explaining and not dry_run:
        errors.append(f"{profile.profile_name} requires --confirm-production-preview.")
    safety_errors, blocked = validate_profile_safety(profile, args, effective_overrides)
    errors.extend(safety_errors)
    if profile.execution_mode == "production_preview" and not errors:
        # The safe bridge exists, but production place remains intentionally locked.
        warnings.append(f"{profile.profile_name} is preview-only; production place remains blocked in this build.")
    expanded = {key: getattr(args, key) for key in profile.expanded_flags if hasattr(args, key)}
    expanded.update({key: bool(getattr(args, key, False)) for key in profile.confirmation_requirements})
    for key in ["confirm_live_canary", "confirm_live_place", "confirm_production_preview"]:
        if hasattr(args, key):
            expanded[key] = bool(getattr(args, key, False))
    expanded.update({key: getattr(args, key) for key in effective_overrides if hasattr(args, key)})
    return SmartProfileResolution(
        selected_profile=name,
        profile=profile,
        execution_mode=profile.execution_mode,
        broker_environment=profile.broker_environment,
        expanded_flags=expanded,
        provider_plan=profile.provider_defaults,
        news_plan=profile.news_defaults,
        sentiment_plan=profile.sentiment_defaults,
        quote_plan=profile.quote_defaults,
        order_plan=profile.order_defaults,
        confirmation_requirements=profile.confirmation_requirements,
        safety_requirements=profile.safety_requirements,
        blocked_overrides=blocked,
        user_overrides=effective_overrides,
        warnings=warnings,
        errors=errors,
        live_locked=bool(profile.locked),
        downgraded_to_profile=downgraded_to,
    )


def _apply_flags(args: Namespace, flags: dict[str, Any]) -> None:
    for key, value in flags.items():
        setattr(args, key.replace("-", "_"), value)


def _explicit_profile_flag_values(args: Namespace, raw_argv: list[str] | None, profile_flags: dict[str, Any]) -> dict[str, Any]:
    if not raw_argv:
        return {}
    explicit: dict[str, Any] = {}
    tokens = [str(token) for token in raw_argv]
    for key in profile_flags:
        dest = key.replace("-", "_")
        option = "--" + dest.replace("_", "-")
        if any(token == option or token.startswith(option + "=") for token in tokens):
            if hasattr(args, dest):
                explicit[dest] = getattr(args, dest)
    return explicit


def _parse_profile_overrides(values: list[str]) -> dict[str, Any]:
    output: dict[str, Any] = {}
    for item in values:
        if "=" not in str(item):
            continue
        key, raw = str(item).split("=", 1)
        output[key.strip().replace("-", "_")] = _coerce(raw.strip())
    return output


def _load_profile_config(path: str | None, profile_name: str) -> dict[str, Any]:
    if not path:
        return {}
    source = Path(path)
    if not source.exists():
        raise SystemExit(f"Profile config not found: {path}")
    payload = json.loads(source.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        return {}
    profile_data = payload.get(profile_name, payload.get("profiles", {}).get(profile_name, {}))
    if isinstance(profile_data, dict):
        return {str(k).replace("-", "_"): v for k, v in profile_data.items()}
    return {}


def _coerce(value: str) -> Any:
    lower = value.lower()
    if lower in {"true", "yes", "1"}:
        return True
    if lower in {"false", "no", "0"}:
        return False
    try:
        if "." in value:
            return float(value)
        return int(value)
    except ValueError:
        return value
