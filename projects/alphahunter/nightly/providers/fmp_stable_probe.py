"""One-call FMP stable endpoint validation."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import PRODUCT_BRAND, brand_metadata

from ..config import resolve_path
from .env_loader import env_status, load_provider_env
from .fmp_client import FMPClient
from .provider_registry import load_provider_config


def run_fmp_stable_probe(
    provider_config_path: str | Path | None = None,
    *,
    symbol: str = "AAPL",
    max_fmp_calls: int = 1,
    request_timeout_seconds: int | None = None,
) -> dict[str, Any]:
    config = load_provider_config(provider_config_path) if provider_config_path else load_provider_config()
    config.setdefault("fmp", {})["base_url"] = config.get("fmp", {}).get("base_url", "https://financialmodelingprep.com/stable")
    config.setdefault("fmp", {})["use_stable_endpoints"] = True
    config.setdefault("fmp", {})["legacy_endpoints_enabled"] = False
    config.setdefault("provider_runtime", {})["max_retries"] = 0
    if request_timeout_seconds:
        config.setdefault("provider_runtime", {})["request_timeout_seconds"] = int(request_timeout_seconds)
    config.setdefault("fmp_budget", {})["enabled"] = True
    config["fmp_budget"]["max_live_calls_per_run"] = int(max_fmp_calls)
    config["fmp_budget"]["max_live_calls_per_ticker"] = int(max_fmp_calls)
    load_provider_env(["ALPHAHUNTER_FMP_API_KEY"])

    client = FMPClient(config)
    response = client.get_company_profile(symbol)
    budget = client.fmp_budget
    rows = response.data if isinstance(response.data, list) else [response.data] if isinstance(response.data, dict) else []
    first = rows[0] if rows and isinstance(rows[0], dict) else {}
    payload = {
        "generated_at": _utc_now(),
        "symbol": symbol,
        "fmp_key_present": env_status("ALPHAHUNTER_FMP_API_KEY") == "present",
        "fmp_base_url": client.base_url,
        "fmp_endpoint_family": response.endpoint_family,
        "endpoint_name": response.endpoint_name,
        "url_path_sanitized": response.url_path_sanitized,
        "fmp_live_request_attempted": int(budget.get("requests_attempted", 0)) == 1,
        "fmp_live_request_succeeded": bool(response.success),
        "fmp_requests_attempted": int(budget.get("requests_attempted", 0)),
        "fmp_requests_succeeded": int(budget.get("requests_succeeded", 0)),
        "fmp_requests_failed": int(budget.get("requests_failed", 0)),
        "legacy_endpoint_error": response.error_type == "legacy_endpoint",
        "last_fmp_http_status": response.status_code,
        "error_type": response.error_type,
        "error_sanitized": response.error_message_sanitized,
        "response_payload_type": type(response.data).__name__,
        "response_record_count": len(rows),
        "sample_keys": sorted(first.keys())[:20] if first else [],
        "company_name_present": bool(first.get("companyName") or first.get("company_name") or first.get("name")) if first else False,
        "provider_calls_made": int(budget.get("requests_attempted", 0)),
        "fmp_calls_made": int(budget.get("requests_attempted", 0)),
        "provider_calls_allowed": True,
        "local_only_mode": False,
        "runtime_events": client.runtime_events,
        "warnings": [] if response.success else ["FMP stable profile probe failed."],
        "errors": [] if response.success else [response.error_message_sanitized or response.error_type or "unknown FMP error"],
    }
    output_paths = write_fmp_stable_probe_outputs(payload)
    payload["output_paths"] = {key: str(value) for key, value in output_paths.items()}
    _update_latest_provider_validation(payload)
    return payload


def write_fmp_stable_probe_outputs(payload: dict[str, Any]) -> dict[str, Path]:
    directory = resolve_path("projects/alphahunter/output/nightly/provider_logs")
    directory.mkdir(parents=True, exist_ok=True)
    paths = {
        "json": directory / "fmp_stable_probe.json",
        "markdown": directory / "fmp_stable_probe.md",
        "provider_runtime_events": directory / "provider_runtime_events.json",
        "fmp_budget_usage": directory / "fmp_budget_usage.json",
    }
    paths["json"].write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    paths["provider_runtime_events"].write_text(json.dumps(payload.get("runtime_events", []), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    budget_payload = {
        "enabled": True,
        "max_live_calls_per_run": 1,
        "requests_attempted": payload.get("fmp_requests_attempted", 0),
        "requests_succeeded": payload.get("fmp_requests_succeeded", 0),
        "requests_failed": payload.get("fmp_requests_failed", 0),
        "circuit_breaker_open": False,
    }
    paths["fmp_budget_usage"].write_text(json.dumps(budget_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    paths["markdown"].write_text(_render_markdown(payload), encoding="utf-8")
    return paths


def _render_markdown(payload: dict[str, Any]) -> str:
    status = "passed" if payload.get("fmp_live_request_succeeded") else "failed"
    lines = [
        "# FMP Stable Endpoint Probe",
        "",
        f"- Status: {status}",
        f"- Symbol: {payload.get('symbol')}",
        f"- FMP key present: {payload.get('fmp_key_present')}",
        f"- Base URL: {payload.get('fmp_base_url')}",
        f"- Endpoint family: {payload.get('fmp_endpoint_family')}",
        f"- Endpoint: {payload.get('url_path_sanitized')}",
        f"- HTTP status: {payload.get('last_fmp_http_status')}",
        f"- Requests attempted: {payload.get('fmp_requests_attempted')}",
        f"- Requests succeeded: {payload.get('fmp_requests_succeeded')}",
        f"- Requests failed: {payload.get('fmp_requests_failed')}",
        f"- Legacy endpoint error: {payload.get('legacy_endpoint_error')}",
        "",
        "## Response Shape",
        "",
        f"- Payload type: {payload.get('response_payload_type')}",
        f"- Record count: {payload.get('response_record_count')}",
        f"- Company name present: {payload.get('company_name_present')}",
        f"- Sample keys: {', '.join(payload.get('sample_keys', [])) or 'none'}",
        "",
        "## Errors",
        "",
    ]
    if payload.get("errors"):
        lines.extend(f"- {error}" for error in payload["errors"])
    else:
        lines.append("- None.")
    lines.append("")
    return "\n".join(lines)


def _update_latest_provider_validation(probe: dict[str, Any]) -> None:
    directory = resolve_path("projects/alphahunter/output/nightly/provider_logs")
    json_path = directory / "latest_provider_validation.json"
    md_path = directory / "latest_provider_validation.md"
    payload: dict[str, Any] = {}
    if json_path.exists():
        try:
            loaded = json.loads(json_path.read_text(encoding="utf-8"))
            payload = loaded if isinstance(loaded, dict) else {}
        except Exception:
            payload = {}
    payload.update({
        **brand_metadata(),
        "fmp_base_url": probe.get("fmp_base_url"),
        "fmp_endpoint_family": probe.get("fmp_endpoint_family"),
        "legacy_endpoint_usage_detected": bool(probe.get("legacy_endpoint_error")),
        "stable_profile_probe_status": "passed" if probe.get("fmp_live_request_succeeded") else "failed",
        "last_fmp_http_status": probe.get("last_fmp_http_status"),
        "fmp_requests_attempted": probe.get("fmp_requests_attempted"),
        "fmp_requests_succeeded": probe.get("fmp_requests_succeeded"),
        "fmp_requests_failed": probe.get("fmp_requests_failed"),
        "fmp_circuit_breaker_open": False,
    })
    json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if md_path.exists():
        text = md_path.read_text(encoding="utf-8")
    else:
        text = f"# {PRODUCT_BRAND} Provider Validation\n"
    section = "\n## FMP Stable Endpoint Status\n\n" + "\n".join([
        f"- Base URL: {probe.get('fmp_base_url')}",
        f"- Endpoint family: {probe.get('fmp_endpoint_family')}",
        f"- Stable profile probe: {'passed' if probe.get('fmp_live_request_succeeded') else 'failed'}",
        f"- Last FMP HTTP status: {probe.get('last_fmp_http_status')}",
        f"- FMP requests attempted: {probe.get('fmp_requests_attempted')}",
        f"- FMP requests succeeded: {probe.get('fmp_requests_succeeded')}",
        f"- FMP requests failed: {probe.get('fmp_requests_failed')}",
        f"- Legacy endpoint usage detected: {bool(probe.get('legacy_endpoint_error'))}",
    ]) + "\n"
    marker = "\n## FMP Stable Endpoint Status\n"
    if marker in text:
        text = text.split(marker, 1)[0].rstrip() + section
    else:
        text = text.rstrip() + "\n" + section
    md_path.write_text(text, encoding="utf-8")


def _utc_now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
