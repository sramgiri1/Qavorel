"""Provider reliability health checks."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from projects.alphahunter.automation.automation_config import resolve_path

from .ops_types import ProviderHealthResult
from .run_monitor import read_json


def check_provider_health(config: dict[str, Any]) -> ProviderHealthResult:
    logs_dir = resolve_path(config.get("paths", {}).get("provider_logs_dir", "projects/alphahunter/output/nightly/provider_logs"))
    summary = read_json(Path(logs_dir) / "latest_provider_summary.json")
    validation = read_json(Path(logs_dir) / "latest_provider_validation.json")
    warnings: list[str] = []
    errors: list[str] = []
    providers = [str(item) for item in summary.get("providers_available", [])]
    if config.get("provider_health", {}).get("require_at_least_one_provider", True) and not providers:
        errors.append("no provider marked available")
    requested = _number(summary.get("tickers_requested")) or _number(validation.get("tickers_requested")) or 0
    failed = _number(summary.get("tickers_failed")) or _number(summary.get("provider_failure_count")) or _number(validation.get("tickers_failed")) or 0
    low_quality = _number(summary.get("low_quality_count")) or _number(validation.get("low_quality_count")) or 0
    failure_rate = (failed / requested) if requested else 0.0
    low_quality_rate = (low_quality / requested) if requested else 0.0
    max_failure = float(config.get("provider_health", {}).get("max_ticker_failure_rate", 0.20))
    max_low_quality = float(config.get("provider_health", {}).get("max_low_quality_rate", 0.35))
    if requested and failure_rate > max_failure:
        errors.append("ticker failure rate above threshold")
    if requested and low_quality_rate > max_low_quality:
        warnings.append("low-quality provider rate above threshold")
    conflicts = int(summary.get("provider_conflict_count") or validation.get("provider_conflict_count") or 0)
    if conflicts:
        warnings.append("provider conflicts present")
    validation_status = str(validation.get("validation_status") or validation.get("status") or "")
    if validation_status == "failed":
        errors.append("provider validation failed")
    elif validation_status == "passed_with_warnings":
        warnings.append("provider validation has warnings")
    status = "failed" if errors else ("warning" if warnings else "healthy")
    return ProviderHealthResult(status=status, providers_available=providers, ticker_failure_rate=failure_rate, low_quality_rate=low_quality_rate, provider_conflict_count=conflicts, warnings=warnings, errors=errors)


def _number(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None
