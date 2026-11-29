"""Audit Qavorel local configuration files."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import PRODUCT_BRAND, brand_metadata, brand_text

from ._common import ensure_output_dir, resolve_path, secret_value_detected, status_from_errors, utc_now, write_json, write_markdown


CONFIG_SPECS: dict[str, list[str]] = {
    "projects/alphahunter/nightly/config/nightly_config.example.json": ["scanner_name", "output_dir", "provider_config_file", "use_directional_signals"],
    "projects/alphahunter/nightly/config/provider_config.example.json": ["provider_mode", "primary_provider", "enabled_providers"],
    "projects/alphahunter/nightly/config/brain_config.example.json": ["schema_version"],
    "projects/alphahunter/nightly/config/calibration_config.example.json": ["schema_version"],
    "projects/alphahunter/nightly/config/outcome_config.example.json": ["schema_version"],
    "projects/alphahunter/nightly/config/triage_config.example.json": ["schema_version"],
    "projects/alphahunter/nightly/config/alert_config.example.json": ["schema_version"],
    "projects/alphahunter/nightly/config/universe_config.example.json": ["schema_version"],
    "projects/alphahunter/nightly/config/lightweight_backtest_config.example.json": ["schema_version"],
    "projects/alphahunter/nightly/config/news_config.example.json": ["schema_version"],
    "projects/alphahunter/nightly/config/freshness_config.example.json": ["schema_version"],
    "projects/alphahunter/nightly/config/sector_watchlist_config.example.json": ["schema_version"],
    "projects/alphahunter/automation/config/automation_config.example.json": ["automation_name", "scanner_command", "email_digest"],
    "projects/alphahunter/automation/config/email_digest_config.example.json": ["digest_name", "input_files", "sections"],
    "projects/alphahunter/ops/config/ops_config.example.json": ["ops_name", "required_outputs", "output"],
    "projects/alphahunter/nightly/config/directional_signal_config.example.json": ["signal_system_name", "explicit_opt_in_required", "environment_flag"],
    "projects/alphahunter/nightly/config/directional_signal_calibration_config.example.json": ["calibration_name", "provider_calls_allowed", "weights", "thresholds"],
}


def run_config_audit(config_paths: list[str] | None = None, *, write_outputs: bool = True) -> dict[str, Any]:
    warnings: list[str] = []
    errors: list[str] = []
    results: list[dict[str, Any]] = []
    specs = {path: CONFIG_SPECS.get(path, []) for path in (config_paths or list(CONFIG_SPECS))}
    for path_value, required_keys in specs.items():
        path = resolve_path(path_value)
        result = _audit_one(path, required_keys)
        results.append(result)
        warnings.extend(f"{path_value}: {warning}" for warning in result["warnings"])
        errors.extend(f"{path_value}: {error}" for error in result["errors"])
    directional = next((item for item in results if item["relative_path"].endswith("directional_signal_config.example.json")), None)
    nightly = next((item for item in results if item["relative_path"].endswith("nightly_config.example.json")), None)
    if nightly and nightly.get("json", {}).get("use_directional_signals") is not False:
        errors.append("directional signals must be disabled by default in nightly config")
    if directional and directional.get("json", {}).get("explicit_opt_in_required") is not True:
        errors.append("directional signal config must require explicit opt-in")
    payload = {
        **brand_metadata(),
        "generated_at": utc_now(),
        "status": status_from_errors(warnings, errors),
        "config_count": len(results),
        "configs": [_without_json(item) for item in results],
        "warnings": warnings,
        "errors": errors,
    }
    if write_outputs:
        output_dir = ensure_output_dir()
        write_json(output_dir / "config_audit.json", payload)
        write_markdown(output_dir / "config_audit.md", render_config_audit_markdown(payload))
    return payload


def render_config_audit_markdown(payload: dict[str, Any]) -> str:
    lines = [
        f"# {PRODUCT_BRAND} Config Audit",
        "",
        f"- Generated at: {payload.get('generated_at')}",
        f"- Status: {payload.get('status')}",
        f"- Config files checked: {payload.get('config_count')}",
        "",
        "## Results",
        "",
    ]
    for item in payload.get("configs", []):
        lines.append(f"- {item['relative_path']}: {item['status']}")
    lines.extend(["", "## Warnings", ""])
    lines.extend([f"- {warning}" for warning in payload.get("warnings", [])] or ["- None"])
    lines.extend(["", "## Errors", ""])
    lines.extend([f"- {error}" for error in payload.get("errors", [])] or ["- None"])
    return brand_text("\n".join(lines) + "\n")


def _audit_one(path: Path, required_keys: list[str]) -> dict[str, Any]:
    warnings: list[str] = []
    errors: list[str] = []
    payload: dict[str, Any] = {}
    if not path.exists():
        return {"path": str(path), "relative_path": _relative(path), "exists": False, "valid_json": False, "status": "failed", "warnings": [], "errors": ["file missing"], "json": {}}
    text = path.read_text(encoding="utf-8")
    if secret_value_detected(text):
        errors.append("secret-like value detected")
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        errors.append(f"invalid JSON: {exc.msg}")
        payload = {}
    for key in required_keys:
        if key not in payload:
            errors.append(f"missing required key: {key}")
    output = payload.get("output")
    if isinstance(output, dict):
        for value in output.values():
            if isinstance(value, str):
                out_path = resolve_path(value)
                if out_path.suffix:
                    out_path.parent.mkdir(parents=True, exist_ok=True)
                else:
                    out_path.mkdir(parents=True, exist_ok=True)
    return {
        "path": str(path),
        "relative_path": _relative(path),
        "exists": True,
        "valid_json": not any(error.startswith("invalid JSON") for error in errors),
        "status": status_from_errors(warnings, errors),
        "warnings": warnings,
        "errors": errors,
        "json": payload,
    }


def _without_json(item: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in item.items() if key != "json"}


def _relative(path: Path) -> str:
    try:
        return str(path.relative_to(resolve_path(".")))
    except ValueError:
        return str(path)
