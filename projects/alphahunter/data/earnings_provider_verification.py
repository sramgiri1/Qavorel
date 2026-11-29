"""Capped live/source verification for earnings calendar providers."""

from __future__ import annotations

import html
import json
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import PRODUCT_BRAND, brand_metadata

from .earnings_calendar import parse_earnings_date
from .earnings_calendar_sources import fetch_fmp_earnings, fetch_nasdaq_earnings
from .earnings_calendar_types import EarningsEvent, EarningsSourceResult

OUT = Path("projects/alphahunter/output/data/earnings_calendar/provider_verification")
VERIFY_JSON = OUT / "latest_earnings_provider_verification.json"
VERIFY_HTML = OUT / "latest_earnings_provider_verification.html"


def run_earnings_provider_verification(
    *,
    target_date: str | date,
    source: str = "all",
    max_calls: int = 1,
    save_raw: bool = True,
    provider_config: dict[str, Any] | None = None,
    http_get: Any | None = None,
) -> dict[str, Any]:
    parsed_date = parse_earnings_date(target_date)
    requested = _sources(source)
    max_calls = max(0, int(max_calls or 0))
    provider_rows: list[dict[str, Any]] = []
    provider_calls_made = 0
    fmp_calls_made = 0
    errors: list[str] = []
    warnings: list[str] = []
    for provider in requested:
        if provider_calls_made >= max_calls * len(requested):
            warnings.append("Provider verification call budget exhausted.")
            break
        if provider == "nasdaq":
            result = fetch_nasdaq_earnings(parsed_date, http_get=http_get)
            provider_calls_made += 1
        elif provider == "fmp":
            if fmp_calls_made >= max_calls:
                warnings.append("FMP verification call budget exhausted.")
                continue
            result = fetch_fmp_earnings(parsed_date, provider_config=_fmp_budget_config(provider_config, max_calls))
            provider_calls_made += 1
            fmp_calls_made += 1
        else:
            continue
        if result.errors:
            errors.extend(f"{provider}: {item}" for item in result.errors)
        if result.warnings:
            warnings.extend(f"{provider}: {item}" for item in result.warnings)
        raw_file = _write_raw(provider, result) if save_raw else None
        provider_rows.append(_provider_row(result, raw_file))
    normalized_count = sum(int(row.get("normalized_event_count") or 0) for row in provider_rows)
    payload = {
        **brand_metadata(),
        "generated_at": _now(),
        "target_date": parsed_date.isoformat(),
        "sources_requested": requested,
        "sources_attempted": [row.get("source") for row in provider_rows],
        "provider_calls_made": provider_calls_made,
        "fmp_calls_made": fmp_calls_made,
        "nasdaq_status": _status(provider_rows, "nasdaq"),
        "fmp_status": _status(provider_rows, "fmp"),
        "raw_files_written": [row.get("raw_file") for row in provider_rows if row.get("raw_file")],
        "normalized_event_count": normalized_count,
        "parser_status": "passed" if normalized_count else "no_events",
        "normal_scanner_invoked": False,
        "email_sent": False,
        "providers": provider_rows,
        "errors": errors,
        "warnings": warnings,
    }
    quality = _verification_quality(payload, max_calls=max_calls)
    payload["quality"] = quality
    payload["errors"].extend(quality["errors"])
    payload["warnings"].extend(quality["warnings"])
    write_provider_verification_outputs(payload)
    return payload


def write_provider_verification_outputs(payload: dict[str, Any]) -> dict[str, str]:
    OUT.mkdir(parents=True, exist_ok=True)
    VERIFY_JSON.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    VERIFY_HTML.write_text(render_provider_verification_html(payload), encoding="utf-8")
    payload["output_paths"] = {"json": str(VERIFY_JSON), "html": str(VERIFY_HTML)}
    return payload["output_paths"]


def render_provider_verification_html(payload: dict[str, Any]) -> str:
    rows = ""
    for row in payload.get("providers", []):
        rows += (
            "<tr>"
            f"<td>{html.escape(str(row.get('source') or ''))}</td>"
            f"<td>{html.escape(str(row.get('status') or ''))}</td>"
            f"<td>{html.escape(str(row.get('http_status') or ''))}</td>"
            f"<td>{html.escape(str(row.get('endpoint_or_url') or ''))}</td>"
            f"<td>{html.escape(str(row.get('normalized_event_count') or 0))}</td>"
            f"<td>{html.escape(str(row.get('report_time_coverage') or ''))}</td>"
            f"<td>{html.escape(str(row.get('raw_file') or ''))}</td>"
            "</tr>"
        )
    rows = rows or "<tr><td colspan='7'>No provider attempts.</td></tr>"
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Earnings Provider Verification</title>"
        "<style>body{font-family:Arial,sans-serif;margin:28px;color:#111827}table{border-collapse:collapse;width:100%}"
        "td,th{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left;vertical-align:top}.meta{color:#64748b}</style></head><body>"
        f"<h1>{PRODUCT_BRAND} Earnings Provider Verification</h1>"
        f"<p class='meta'>Target date: {html.escape(str(payload.get('target_date') or ''))}. Normal scanner/email/sandbox paths are not run by this command.</p>"
        "<table><thead><tr><th>Source</th><th>Status</th><th>HTTP</th><th>Endpoint</th><th>Events</th><th>Time Coverage</th><th>Raw File</th></tr></thead>"
        f"<tbody>{rows}</tbody></table>"
        f"<h2>Warnings</h2><pre>{html.escape(json.dumps(payload.get('warnings', []), indent=2))}</pre>"
        f"<h2>Errors</h2><pre>{html.escape(json.dumps(payload.get('errors', []), indent=2))}</pre>"
        f"<h2>Quality</h2><pre>{html.escape(json.dumps(payload.get('quality', {}), indent=2, sort_keys=True))}</pre>"
        "</body></html>"
    )


def _provider_row(result: EarningsSourceResult, raw_file: str | None) -> dict[str, Any]:
    events = result.events
    return {
        "source": result.source,
        "endpoint_or_url": result.source_url,
        "status": "succeeded" if result.success else "failed",
        "http_status": result.http_status,
        "content_type": result.content_type,
        "raw_event_count": _raw_count(result.raw_payload),
        "normalized_event_count": len(events),
        "report_time_coverage": _coverage(events, "report_time", empty_values={"unknown", "", None}),
        "eps_estimate_coverage": _coverage(events, "eps_estimate"),
        "revenue_estimate_coverage": _coverage(events, "revenue_estimate"),
        "sample_redacted_events": [event.to_dict() for event in events[:3]],
        "raw_file": raw_file,
        "errors": result.errors,
        "warnings": result.warnings,
    }


def _write_raw(source: str, result: EarningsSourceResult) -> str:
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"latest_{source}_raw.json"
    path.write_text(json.dumps(result.raw_payload, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")
    return str(path)


def _sources(source: str) -> list[str]:
    value = str(source or "all").lower()
    if value == "all":
        return ["nasdaq", "fmp"]
    if value in {"nasdaq", "fmp"}:
        return [value]
    return ["nasdaq"]


def _raw_count(payload: Any) -> int:
    if isinstance(payload, list):
        return len(payload)
    if isinstance(payload, dict):
        for key in ("rows", "data", "earnings", "calendar"):
            value = payload.get(key)
            if isinstance(value, list):
                return len(value)
            if isinstance(value, dict):
                nested = _raw_count(value)
                if nested:
                    return nested
    return 0


def _coverage(events: list[EarningsEvent], attr: str, empty_values: set[Any] | None = None) -> str:
    if not events:
        return "0/0"
    empty = empty_values or {None, ""}
    count = sum(1 for event in events if getattr(event, attr, None) not in empty)
    return f"{count}/{len(events)}"


def _status(rows: list[dict[str, Any]], source: str) -> str:
    row = next((item for item in rows if item.get("source") == source), None)
    return str(row.get("status")) if row else "not_attempted"


def _verification_quality(payload: dict[str, Any], *, max_calls: int) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    requested = payload.get("sources_requested", []) if isinstance(payload.get("sources_requested"), list) else []
    if int(payload.get("provider_calls_made") or 0) > int(max_calls) * len(requested):
        errors.append("Provider verification exceeded configured provider call budget.")
    if int(payload.get("fmp_calls_made") or 0) > int(max_calls):
        errors.append("Provider verification exceeded configured FMP call budget.")
    if payload.get("email_sent"):
        errors.append("Provider verification sent email.")
    if payload.get("normal_scanner_invoked"):
        errors.append("Provider verification ran normal scanner.")
    for row in payload.get("providers", []):
        endpoint = str(row.get("endpoint_or_url") or "")
        source = str(row.get("source") or "")
        if source == "fmp" and "/stable/earnings-calendar" not in endpoint:
            errors.append("FMP provider verification did not use the stable earnings-calendar endpoint.")
        if "/api/v3/earning_calendar" in endpoint or "/api/v3/earnings-calendar" in endpoint:
            errors.append("Legacy FMP earnings calendar endpoint was used.")
        if source == "nasdaq" and int(row.get("normalized_event_count") or 0) == 0:
            warnings.append("Nasdaq parser returned zero events.")
        if row.get("report_time_coverage") in {"0/0", "0/1", "0/2", "0/3"}:
            warnings.append(f"{source}: report time coverage is low.")
        if row.get("eps_estimate_coverage") in {"0/0", "0/1", "0/2", "0/3"}:
            warnings.append(f"{source}: EPS estimate coverage is low.")
        if row.get("revenue_estimate_coverage") in {"0/0", "0/1", "0/2", "0/3"}:
            warnings.append(f"{source}: revenue estimate coverage is low.")
    return {
        "status": "failed" if errors else "passed_with_warnings" if warnings else "passed",
        "errors": errors,
        "warnings": warnings,
    }


def _fmp_budget_config(provider_config: dict[str, Any] | None, max_calls: int) -> dict[str, Any]:
    cfg = dict(provider_config or {})
    cfg.setdefault("fmp_budget", {})
    cfg["fmp_budget"].update({"enabled": True, "max_live_calls_per_run": int(max_calls), "max_live_calls_per_ticker": int(max_calls)})
    return cfg


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
