"""Provider validation report rendering."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import PRODUCT_BRAND, brand_metadata, brand_text

from ..config import resolve_path
from .provider_validation import validate_provider_run

DISCLAIMER = (
    "This provider report is for scanner data quality review only. "
    "It is not investment advice and does not recommend buying, selling, or holding any security."
)

BANNED_TERMS = [
    r"\bbuy\b",
    r"\bsell\b",
    r"\btrade\s+now\b",
    r"\bguaranteed\b",
    r"\bsure\s+thing\b",
    r"will\s+outperform",
    r"skyrocket",
    r"next\s+nvidia",
    r"next\s+sandisk",
    r"risk-free",
]


def write_provider_report(
    output_dir: str | Path,
    summary: dict[str, Any],
    field_sources: list[dict[str, Any]],
    failures: list[dict[str, Any]],
    conflicts: list[dict[str, Any]],
    *,
    fmp_key_status: str = "missing",
) -> dict[str, Path]:
    directory = resolve_path(output_dir) / "provider_logs"
    directory.mkdir(parents=True, exist_ok=True)
    validation = validate_provider_run(summary, field_sources, failures, conflicts, fmp_key_status=fmp_key_status)
    validation.update({key: value for key, value in brand_metadata().items() if key not in validation})
    paths = {
        "latest_provider_validation": directory / "latest_provider_validation.json",
        "latest_provider_validation_markdown": directory / "latest_provider_validation.md",
        "provider_conflicts": directory / "provider_conflicts.json",
    }
    _write_json(paths["latest_provider_validation"], validation)
    _write_json(paths["provider_conflicts"], conflicts)
    markdown = render_provider_validation_markdown(summary, validation, failures, conflicts)
    if contains_banned_language(markdown):
        raise ValueError("provider report contains banned recommendation language outside the required disclaimer")
    paths["latest_provider_validation_markdown"].write_text(markdown, encoding="utf-8")
    return paths


def render_provider_validation_markdown(summary: dict[str, Any], validation: dict[str, Any], failures: list[dict[str, Any]], conflicts: list[dict[str, Any]]) -> str:
    coverage = validation.get("field_coverage", {})
    field_counts = summary.get("field_source_counts", {})
    lines = [
        f"# {PRODUCT_BRAND} Provider Validation",
        "",
        "## Provider Summary",
        "",
        f"- Validation status: {validation.get('validation_status')}",
        f"- Provider mode: {summary.get('provider_mode')}",
        f"- Enabled providers: {', '.join(summary.get('providers_enabled', [])) or 'none'}",
        f"- Available providers: {', '.join(summary.get('providers_available', [])) or 'none'}",
        f"- Primary provider: {summary.get('primary_provider')}",
        f"- FMP key status: {validation.get('fmp_key_status')}",
        f"- FMP provider available: {validation.get('fmp_provider_available')}",
        f"- FMP success rate: {_pct(validation.get('fmp_success_rate'))}",
        f"- FMP base URL: {validation.get('fmp_base_url')}",
        f"- FMP endpoint family: {validation.get('fmp_endpoint_family')}",
        f"- Legacy endpoint usage detected: {validation.get('legacy_endpoint_usage_detected')}",
        f"- Stable profile probe status: {validation.get('stable_profile_probe_status') or 'not run'}",
        f"- Last FMP HTTP status: {validation.get('last_fmp_http_status') or 'n/a'}",
        f"- FMP requests attempted/succeeded/failed: {validation.get('fmp_requests_attempted', 0)}/{validation.get('fmp_requests_succeeded', 0)}/{validation.get('fmp_requests_failed', 0)}",
        f"- FMP circuit breaker open: {validation.get('fmp_circuit_breaker_open')}",
        "",
        "## Field Coverage",
        "",
        f"- FMP field count: {field_counts.get('fmp', 0)}",
        f"- Finnhub field count: {field_counts.get('finnhub', 0)}",
        f"- yfinance field count: {field_counts.get('yfinance', 0)}",
        f"- Company profile coverage fields: {coverage.get('company_profile', 0)}",
        f"- Quote coverage fields: {coverage.get('quote', 0)}",
        f"- Market cap coverage fields: {coverage.get('market_cap', 0)}",
        f"- Revenue growth coverage fields: {coverage.get('revenue_growth', 0)}",
        f"- Free cash flow coverage fields: {coverage.get('free_cash_flow', 0)}",
        f"- Debt/equity coverage fields: {coverage.get('debt_to_equity', 0)}",
        f"- Earnings date coverage fields: {coverage.get('earnings_date', 0)}",
        f"- News/catalyst coverage fields: {coverage.get('news_catalyst', 0)}",
        "",
        "## Fallback Usage",
        "",
        f"- Fallback counts: {json.dumps(summary.get('fallback_counts', {}), sort_keys=True)}",
        f"- Fallback usage rate: {_pct(validation.get('fallback_usage_rate'))}",
        "",
        "## Provider Conflicts",
        "",
    ]
    if conflicts:
        for conflict in conflicts[:20]:
            lines.append(f"- {conflict.get('ticker', 'unknown')} {conflict.get('field_name')}: {conflict.get('provider_a')} vs {conflict.get('provider_b')} ({conflict.get('difference_percent')}%).")
    else:
        lines.append("- No provider conflicts recorded.")
    lines.extend([
        "",
        "## Ticker Failures",
        "",
    ])
    if failures:
        for failure in failures[:20]:
            lines.append(f"- {failure.get('ticker')} {failure.get('provider')} {failure.get('stage')}: {failure.get('error_type')}.")
    else:
        lines.append("- No provider failures recorded.")
    lines.extend([
        "",
        "## Data Quality Distribution",
        "",
        f"- Low-quality ticker count: {validation.get('low_quality_count', 0)}",
        f"- Cache hits/misses: {validation.get('cache_hit_count', 0)}/{validation.get('cache_miss_count', 0)}",
        "",
        "## Recommended Data Fixes",
        "",
        *_fix_lines(validation),
        "",
        "## Disclaimer",
        "",
        DISCLAIMER,
        "",
    ])
    return brand_text("\n".join(lines))


def contains_banned_language(text: str) -> bool:
    cleaned = text.replace(DISCLAIMER, "").lower()
    return any(re.search(pattern, cleaned, flags=re.IGNORECASE) for pattern in BANNED_TERMS)


def _fix_lines(validation: dict[str, Any]) -> list[str]:
    output = []
    if validation.get("fmp_key_status") != "present":
        output.append("- Add `QAVOREL_FMP_API_KEY` locally to improve profile and fundamental coverage; legacy `ALPHAHUNTER_FMP_API_KEY` still works as a fallback.")
    if validation.get("provider_conflict_count", 0):
        output.append("- Review provider conflict log for price or market-cap differences.")
    if validation.get("fallback_usage_rate", 0) > 0.5:
        output.append("- Review FMP field coverage because fallback usage is elevated.")
    if validation.get("legacy_endpoint_usage_detected"):
        output.append("- Legacy FMP endpoint usage detected. Use stable endpoints before running FMP-enabled scanner.")
    if not output:
        output.append("- No immediate provider data fixes flagged.")
    return output


def _pct(value: Any) -> str:
    return "n/a" if not isinstance(value, (int, float)) else f"{value * 100:.1f}%"


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
