"""Write Qavorel operations health reports."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.automation.automation_config import resolve_path
from projects.alphahunter.branding.brand import PRODUCT_BRAND, brand_metadata, brand_text

from .ops_config import history_dir, output_paths


OPS_DISCLAIMER = "This operations report is for local system monitoring only. It is not investment advice and does not recommend buying, selling, or holding any security."


def write_ops_report(config: dict[str, Any], health: dict[str, Any]) -> dict[str, str]:
    paths = output_paths(config)
    for path in paths.values():
        path.parent.mkdir(parents=True, exist_ok=True)
    latest_json = paths.get("latest_health_json", resolve_path("projects/alphahunter/output/ops/latest_health.json"))
    latest_md = paths.get("latest_health_md", resolve_path("projects/alphahunter/output/ops/latest_health.md"))
    summary_path = paths.get("latest_ops_summary_json", resolve_path("projects/alphahunter/output/ops/latest_ops_summary.json"))
    health = {**brand_metadata(), **health}
    latest_json.write_text(json.dumps(health, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    latest_md.write_text(render_ops_markdown(health), encoding="utf-8")
    summary = build_ops_summary(health, str(latest_md))
    summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    hist = history_dir(config) / f"{_date_stamp()}_health.json"
    hist.write_text(json.dumps(health, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return {
        "latest_health_json": str(latest_json),
        "latest_health_md": str(latest_md),
        "latest_ops_summary_json": str(summary_path),
        "history_snapshot": str(hist),
    }


def build_ops_summary(health: dict[str, Any], health_report_path: str) -> dict[str, Any]:
    stale = health.get("stale_reports", {})
    return {
        **brand_metadata(),
        "generated_at": health.get("generated_at"),
        "overall_status": health.get("overall_status"),
        "manual_attention_required": bool(health.get("manual_attention_required")),
        "latest_scanner_run_status": health.get("run", {}).get("scanner_status"),
        "latest_automation_status": health.get("run", {}).get("automation_status"),
        "latest_email_status": health.get("email_health", {}).get("status"),
        "latest_digest_status": health.get("digest_health", {}).get("status"),
        "latest_provider_status": health.get("provider_health", {}).get("status"),
        "stale_report_status": stale.get("status"),
        "lock_status": health.get("lock_status", {}).get("status"),
        "retry_status": health.get("retry_status", {}).get("status"),
        "runtime_guardrail_status": health.get("runtime_guardrails", {}).get("status"),
        "missing_required_outputs": stale.get("missing_required_outputs", []),
        "warnings": health.get("warnings", []),
        "errors": health.get("errors", []),
        "health_report_path": health_report_path,
    }


def render_ops_markdown(health: dict[str, Any]) -> str:
    stale = health.get("stale_reports", {})
    lines = [
        f"# {PRODUCT_BRAND} Local Health Summary",
        "",
        "## Overall Status",
        f"- Status: {health.get('overall_status')}",
        f"- Manual attention required: {bool(health.get('manual_attention_required'))}",
        f"- Generated at: {health.get('generated_at')}",
        "",
        "## Last Run Status",
        f"- Automation: {health.get('run', {}).get('automation_status')}",
        f"- Scanner: {health.get('run', {}).get('scanner_status')}",
        "",
        "## Scanner Status",
        f"- Errors: {', '.join(health.get('run', {}).get('errors', [])) or 'none'}",
        "",
        "## Email Status",
        f"- Status: {health.get('email_health', {}).get('status')}",
        f"- Sent: {health.get('email_health', {}).get('email_sent')}",
        "",
        "## Digest Status",
        f"- Status: {health.get('digest_health', {}).get('status')}",
        f"- HTML exists: {health.get('digest_health', {}).get('html_exists')}",
        "",
        "## Provider Health",
        f"- Status: {health.get('provider_health', {}).get('status')}",
        f"- Providers: {', '.join(health.get('provider_health', {}).get('providers_available', [])) or 'none'}",
        "",
        "## Stale Report Check",
        f"- Status: {stale.get('status')}",
        f"- Missing required outputs: {', '.join(stale.get('missing_required_outputs', [])) or 'none'}",
        "",
        "## Lock Status",
        f"- Status: {health.get('lock_status', {}).get('status')}",
        "",
        "## Retry Status",
        f"- Status: {health.get('retry_status', {}).get('status')}",
        "",
        "## Runtime Guardrails",
        f"- Status: {health.get('runtime_guardrails', {}).get('status')}",
        f"- FMP circuit breaker open: {health.get('runtime_guardrails', {}).get('fmp_budget', {}).get('circuit_breaker_open')}",
        f"- FMP calls attempted: {health.get('runtime_guardrails', {}).get('fmp_budget', {}).get('requests_attempted')}",
        "",
        "## Cron / Launchd Notes",
        f"- Cron: {health.get('cron_health', {}).get('status')}",
        f"- Launchd template: {health.get('launchd', {}).get('template_exists')}",
        "",
        "## Log Rotation Summary",
        "- See latest ops summary for rotation details when log rotation is invoked.",
        "",
        "## Manual Attention Items",
        *[f"- {item}" for item in (health.get("errors", []) or health.get("warnings", []) or ["none"])],
        "",
        "## Output Paths",
        "- projects/alphahunter/output/ops/latest_health.json",
        "- projects/alphahunter/output/ops/latest_ops_summary.json",
        "",
        "## Disclaimer",
        OPS_DISCLAIMER,
        "",
    ]
    return brand_text("\n".join(lines))


def _date_stamp() -> str:
    return datetime.now(timezone.utc).date().isoformat()
