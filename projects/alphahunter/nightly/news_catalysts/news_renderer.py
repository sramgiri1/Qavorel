"""Render news/catalyst gate artifacts."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import PRODUCT_BRAND, brand_text
from projects.alphahunter.branding.brand_assets import favicon_data_uri


def render_news_gate_html(payload: dict[str, Any]) -> str:
    rows = "".join(_summary_row(item) for item in payload.get("summaries", []))
    body_rows = rows or '<tr><td colspan="7">No news gate rows.</td></tr>'
    return brand_text(
        "<!doctype html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
        f"<title>{PRODUCT_BRAND} News Catalyst Gate</title><link rel='icon' href='{favicon_data_uri()}'>"
        "<style>body{font-family:Arial,sans-serif;background:#f6f8fb;color:#111827;padding:24px}"
        "main{max-width:1180px;margin:auto;background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:18px}"
        "table{width:100%;border-collapse:collapse}th,td{padding:8px;border-bottom:1px solid #e5e7eb;text-align:left;vertical-align:top;font-size:13px}"
        ".blocked{color:#991b1b;font-weight:700}.passed{color:#047857;font-weight:700}.warning,.unavailable,.stale{color:#b45309;font-weight:700}</style>"
        "</head><body><main>"
        f"<h1>{PRODUCT_BRAND} News Catalyst Gate</h1>"
        f"<p>Generated {html.escape(str(payload.get('generated_at') or ''))}. Provider calls made: {html.escape(str(payload.get('news_provider_calls_made') or 0))}.</p>"
        "<table><thead><tr><th>Ticker</th><th>Provider</th><th>Provider Status</th><th>Checked</th><th>Risk</th><th>Gate</th><th>Sandbox Impact</th><th>Top Headline</th><th>Reason</th></tr></thead>"
        f"<tbody>{body_rows}</tbody></table>"
        "</main></body></html>"
    )


def render_news_catalysts_html(payload: dict[str, Any]) -> str:
    rows = []
    for event in payload.get("events", []):
        if not isinstance(event, dict):
            continue
        rows.append(
            "<tr>"
            f"<td>{html.escape(str(event.get('ticker') or ''))}</td>"
            f"<td>{html.escape(str(event.get('headline') or ''))}</td>"
            f"<td>{html.escape(str(event.get('source') or event.get('provider') or ''))}</td>"
            f"<td>{html.escape(str(event.get('published_at') or ''))}</td>"
            f"<td>{html.escape(str(event.get('sentiment_label') or ''))}</td>"
            f"<td>{html.escape(str(event.get('severity') or ''))}</td>"
            f"<td>{html.escape(str(event.get('category') or ''))}</td>"
            "</tr>"
        )
    body_rows = "".join(rows) or '<tr><td colspan="7">No catalyst headlines.</td></tr>'
    return brand_text(
        "<!doctype html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
        f"<title>{PRODUCT_BRAND} News Catalysts</title><link rel='icon' href='{favicon_data_uri()}'>"
        "<style>body{font-family:Arial,sans-serif;background:#f6f8fb;color:#111827;padding:24px}main{max-width:1180px;margin:auto;background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:18px}table{width:100%;border-collapse:collapse}th,td{padding:8px;border-bottom:1px solid #e5e7eb;text-align:left;vertical-align:top;font-size:13px}</style>"
        "</head><body><main>"
        f"<h1>{PRODUCT_BRAND} News Catalysts</h1>"
        "<table><thead><tr><th>Ticker</th><th>Headline</th><th>Source</th><th>Published</th><th>Sentiment</th><th>Severity</th><th>Category</th></tr></thead>"
        f"<tbody>{body_rows}</tbody></table>"
        "</main></body></html>"
    )


def render_news_diagnostics_html(payload: dict[str, Any]) -> str:
    return brand_text(
        "<!doctype html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
        f"<title>{PRODUCT_BRAND} News Diagnostics</title><link rel='icon' href='{favicon_data_uri()}'>"
        "<style>body{font-family:Arial,sans-serif;background:#f6f8fb;color:#111827;padding:24px}main{max-width:1180px;margin:auto;background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:18px}pre{white-space:pre-wrap}</style>"
        f"</head><body><main><h1>{PRODUCT_BRAND} News Diagnostics</h1><pre>{html.escape(json.dumps(payload, indent=2, sort_keys=True))}</pre></main></body></html>"
    )


def write_news_outputs(payload: dict[str, Any], output_dir: str | Path) -> dict[str, str]:
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = {
        "news_catalysts_json": str(out / "latest_news_catalysts.json"),
        "news_catalysts_html": str(out / "latest_news_catalysts.html"),
        "news_gate_json": str(out / "latest_news_gate.json"),
        "news_gate_html": str(out / "latest_news_gate.html"),
        "news_summary_json": str(out / "latest_news_summary.json"),
        "news_diagnostics_json": str(out / "latest_news_diagnostics.json"),
        "news_diagnostics_html": str(out / "latest_news_diagnostics.html"),
        "news_provider_routing_json": str(out / "latest_news_provider_routing.json"),
        "news_provider_routing_html": str(out / "latest_news_provider_routing.html"),
        "finnhub_diagnostics_json": str(out / "latest_finnhub_diagnostics.json"),
        "finnhub_diagnostics_html": str(out / "latest_finnhub_diagnostics.html"),
        "marketaux_diagnostics_json": str(out / "latest_marketaux_diagnostics.json"),
        "marketaux_diagnostics_html": str(out / "latest_marketaux_diagnostics.html"),
        "news_rerank_json": str(out / "latest_news_rerank.json"),
        "news_rerank_html": str(out / "latest_news_rerank.html"),
    }
    events = [event for rows in payload.get("events_by_ticker", {}).values() for event in rows]
    summary_payload = {
        **{key: value for key, value in payload.items() if key not in {"events_by_ticker"}},
        "summaries": [summary.to_dict() if hasattr(summary, "to_dict") else summary for summary in payload.get("summaries", {}).values()],
    }
    catalyst_payload = {**summary_payload, "events": [event.to_dict() if hasattr(event, "to_dict") else event for event in events]}
    Path(paths["news_gate_json"]).write_text(json.dumps(summary_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    Path(paths["news_catalysts_json"]).write_text(json.dumps(catalyst_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    Path(paths["news_summary_json"]).write_text(json.dumps(_summary_counts(summary_payload), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    Path(paths["news_diagnostics_json"]).write_text(json.dumps(payload.get("diagnostics", []), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    Path(paths["news_provider_routing_json"]).write_text(json.dumps(_routing_rows(payload), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    finnhub_payload = _finnhub_diagnostics(payload)
    marketaux_payload = _provider_diagnostics(payload, provider="marketaux")
    Path(paths["finnhub_diagnostics_json"]).write_text(json.dumps(finnhub_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    Path(paths["marketaux_diagnostics_json"]).write_text(json.dumps(marketaux_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    Path(paths["news_rerank_json"]).write_text(json.dumps(payload.get("rerank", []), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    Path(paths["news_gate_html"]).write_text(render_news_gate_html(summary_payload), encoding="utf-8")
    Path(paths["news_catalysts_html"]).write_text(render_news_catalysts_html(catalyst_payload), encoding="utf-8")
    Path(paths["news_diagnostics_html"]).write_text(render_news_diagnostics_html(payload.get("diagnostics", [])), encoding="utf-8")
    Path(paths["news_provider_routing_html"]).write_text(render_provider_routing_html(_routing_rows(payload)), encoding="utf-8")
    Path(paths["finnhub_diagnostics_html"]).write_text(render_finnhub_diagnostics_html(finnhub_payload), encoding="utf-8")
    Path(paths["marketaux_diagnostics_html"]).write_text(render_provider_diagnostics_html(marketaux_payload, "Marketaux"), encoding="utf-8")
    Path(paths["news_rerank_html"]).write_text(render_news_rerank_html(payload.get("rerank", [])), encoding="utf-8")
    return paths


def _summary_row(item: dict[str, Any]) -> str:
    status = str(item.get("news_gate_status") or "")
    return (
        "<tr>"
        f"<td>{html.escape(str(item.get('ticker') or ''))}</td>"
        f"<td>{html.escape(str(item.get('news_provider_used') or ''))}</td>"
        f"<td>{html.escape(str(item.get('provider_status') or ''))}</td>"
        f"<td>{'yes' if item.get('latest_news_checked') else 'no'}</td>"
        f"<td>{html.escape(str(item.get('catalyst_risk_label') or ''))}</td>"
        f"<td class='{html.escape(status)}'>{html.escape(status)}</td>"
        f"<td>{html.escape(_sandbox_impact(item))}</td>"
        f"<td>{html.escape(str(item.get('latest_material_headline') or ''))}</td>"
        f"<td>{html.escape(str(item.get('news_gate_reason') or ''))}</td>"
        "</tr>"
    )


def _sandbox_impact(item: dict[str, Any]) -> str:
    action = str(item.get("catalyst_action") or "")
    status = str(item.get("news_gate_status") or "")
    if action == "allow_sandbox" and status in {"passed", "warning"}:
        return "allowed"
    if status in {"unavailable", "stale", "blocked"} or action == "block_sandbox":
        return "blocked"
    return "analysis-only"


def _summary_counts(payload: dict[str, Any]) -> dict[str, Any]:
    summaries = payload.get("summaries", [])
    return {
        "generated_at": payload.get("generated_at"),
        "mode": "news_catalyst_summary",
        "tickers_checked": len(summaries),
        "latest_news_checked_count": sum(1 for item in summaries if item.get("latest_news_checked")),
        "news_unavailable_count": sum(1 for item in summaries if item.get("news_gate_status") == "unavailable"),
        "news_stale_count": sum(1 for item in summaries if item.get("news_gate_status") == "stale"),
        "news_blocked_count": sum(1 for item in summaries if item.get("news_gate_status") == "blocked"),
        "news_provider_calls_made": payload.get("news_provider_calls_made", 0),
    }


def render_provider_routing_html(rows: list[dict[str, Any]]) -> str:
    body = "".join(
        "<tr>"
        f"<td>{html.escape(str(item.get('ticker') or ''))}</td>"
        f"<td>{html.escape(str(item.get('provider_selected') or ''))}</td>"
        f"<td>{html.escape(str(item.get('provider_status') or ''))}</td>"
        f"<td>{html.escape(str(item.get('news_source_mode') or ''))}</td>"
        f"<td>{'yes' if item.get('live_news_verified') else 'no'}</td>"
        f"<td>{html.escape(str(item.get('headline_count') or 0))}</td>"
        f"<td>{html.escape(_attempt_summary(item.get('providers_attempted') or []))}</td>"
        "</tr>"
        for item in rows
    ) or "<tr><td colspan='7'>No provider routing rows.</td></tr>"
    return brand_text(
        "<!doctype html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
        f"<title>{PRODUCT_BRAND} News Provider Routing</title><link rel='icon' href='{favicon_data_uri()}'>"
        "<style>body{font-family:Arial,sans-serif;background:#f6f8fb;color:#111827;padding:24px}main{max-width:1180px;margin:auto;background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:18px}table{width:100%;border-collapse:collapse}th,td{padding:8px;border-bottom:1px solid #e5e7eb;text-align:left;vertical-align:top;font-size:13px}</style>"
        "</head><body><main><h1>News Provider Routing</h1>"
        "<table><thead><tr><th>Ticker</th><th>Selected</th><th>Status</th><th>Mode</th><th>Live Verified</th><th>Headlines</th><th>Attempts</th></tr></thead>"
        f"<tbody>{body}</tbody></table></main></body></html>"
    )


def render_news_rerank_html(rows: list[dict[str, Any]]) -> str:
    body = "".join(
        "<tr>"
        f"<td>{html.escape(str(item.get('ticker') or ''))}</td>"
        f"<td>{html.escape(str(item.get('section') or ''))}</td>"
        f"<td>{html.escape(str(item.get('rank_before_news') or ''))}</td>"
        f"<td>{html.escape(str(item.get('rank_after_news') or ''))}</td>"
        f"<td>{html.escape(str(item.get('base_setup_score') or ''))}</td>"
        f"<td>{html.escape(str(item.get('catalyst_score') or ''))}</td>"
        f"<td>{html.escape(str(item.get('news_freshness_score') or ''))}</td>"
        f"<td>{html.escape(str(item.get('catalyst_risk_penalty') or ''))}</td>"
        f"<td>{html.escape(str(item.get('final_setup_score') or ''))}</td>"
        f"<td>{html.escape(str(item.get('news_gate_status') or ''))}</td>"
        f"<td>{html.escape(str(item.get('blocked_reason') or ''))}</td>"
        "</tr>"
        for item in rows
    ) or "<tr><td colspan='11'>No rerank rows.</td></tr>"
    return brand_text(
        "<!doctype html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
        f"<title>{PRODUCT_BRAND} News Rerank</title><link rel='icon' href='{favicon_data_uri()}'>"
        "<style>body{font-family:Arial,sans-serif;background:#f6f8fb;color:#111827;padding:24px}main{max-width:1180px;margin:auto;background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:18px}table{width:100%;border-collapse:collapse}th,td{padding:8px;border-bottom:1px solid #e5e7eb;text-align:left;vertical-align:top;font-size:13px}</style>"
        "</head><body><main><h1>News-Aware Setup Rerank</h1>"
        "<table><thead><tr><th>Ticker</th><th>Section</th><th>Before</th><th>After</th><th>Base</th><th>Catalyst</th><th>Freshness</th><th>Penalty</th><th>Final</th><th>Gate</th><th>Reason</th></tr></thead>"
        f"<tbody>{body}</tbody></table></main></body></html>"
    )


def _routing_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    routing = payload.get("provider_routing", {})
    if isinstance(routing, dict):
        return [item for item in routing.values() if isinstance(item, dict)]
    return [item for item in routing if isinstance(item, dict)] if isinstance(routing, list) else []


def _finnhub_diagnostics(payload: dict[str, Any]) -> dict[str, Any]:
    return _provider_diagnostics(payload, provider="finnhub")


def _provider_diagnostics(payload: dict[str, Any], *, provider: str) -> dict[str, Any]:
    rows = []
    for item in payload.get("diagnostics", []):
        if isinstance(item, dict) and str(item.get("provider") or "").replace("-", "_") == provider:
            rows.append(item)
    summaries = [item for item in payload.get("summaries", {}).values()] if isinstance(payload.get("summaries"), dict) else payload.get("summaries", [])
    summary_rows = [item.to_dict() if hasattr(item, "to_dict") else item for item in summaries if isinstance(item, dict) or hasattr(item, "to_dict")]
    return {
        "generated_at": payload.get("generated_at"),
        "provider": provider,
        "tickers_requested": [item.get("ticker") for item in summary_rows],
        f"tickers_checked_through_{provider}": [item.get("ticker") for item in summary_rows if item.get("news_provider_used") == provider],
        "cache_hits": sum(1 for item in summary_rows if item.get("provider_status") == "cache_fresh"),
        f"{provider}_calls_made": sum(1 for item in rows if _provider_attempt_used_call(item)),
        f"{provider}_calls_succeeded": sum(1 for item in rows if item.get("provider_status") == "succeeded"),
        f"{provider}_no_results_count": sum(1 for item in rows if item.get("provider_status") == "no_results"),
        f"{provider}_usage_limit_reached_count": sum(1 for item in rows if item.get("provider_status") == "usage_limit_reached"),
        f"{provider}_rate_limited_count": sum(1 for item in rows if item.get("provider_status") == "rate_limited"),
        f"{provider}_restricted_count": sum(1 for item in rows if item.get("provider_status") == "restricted"),
        f"{provider}_runtime_calls_skipped_count": sum(1 for item in rows if item.get("runtime_calls_skipped")),
        f"{provider}_unauthorized_count": sum(1 for item in rows if item.get("provider_status") == "unauthorized"),
        f"{provider}_failed_count": sum(1 for item in rows if item.get("provider_status") in {"failed", "timeout", "invalid_response"}),
        "sandbox_blocked_by_news_count": sum(1 for item in summary_rows if item.get("catalyst_action") == "block_sandbox"),
        "sandbox_allowed_by_news_count": sum(1 for item in summary_rows if item.get("catalyst_action") == "allow_sandbox"),
        "per_ticker_provider_status": {item.get("ticker"): item.get("provider_status") for item in summary_rows},
        "provider_attempts": rows,
    }


def _provider_attempt_used_call(item: dict[str, Any]) -> bool:
    if item.get("runtime_calls_skipped"):
        return False
    if item.get("event") == "marketaux_capability_probe_skipped":
        return False
    if item.get("error_type") in {"capability_probe_skip", "capability_probe_budget_exhausted", "missing_provider_or_key", "cache_miss"}:
        return False
    return item.get("provider_status") != "not_configured"


def render_finnhub_diagnostics_html(payload: dict[str, Any]) -> str:
    return render_provider_diagnostics_html(payload, "Finnhub")


def render_provider_diagnostics_html(payload: dict[str, Any], display_name: str) -> str:
    provider = str(payload.get("provider") or display_name.lower())
    rows = "".join(
        "<tr>"
        f"<td>{html.escape(str(item.get('ticker') or ''))}</td>"
        f"<td>{html.escape(str(item.get('provider_status') or ''))}</td>"
        f"<td>{html.escape(str(item.get('event_count') or 0))}</td>"
        f"<td>{html.escape(str(item.get('error_type') or ''))}</td>"
        "</tr>"
        for item in payload.get("provider_attempts", [])
    ) or f"<tr><td colspan='4'>No {html.escape(display_name)} attempts recorded.</td></tr>"
    return brand_text(
        "<!doctype html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
        f"<title>{PRODUCT_BRAND} {html.escape(display_name)} Diagnostics</title><link rel='icon' href='{favicon_data_uri()}'>"
        "<style>body{font-family:Arial,sans-serif;background:#f6f8fb;color:#111827;padding:24px}main{max-width:1180px;margin:auto;background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:18px}table{width:100%;border-collapse:collapse}th,td{padding:8px;border-bottom:1px solid #e5e7eb;text-align:left;vertical-align:top;font-size:13px}</style>"
        f"</head><body><main><h1>{html.escape(display_name)} News Diagnostics</h1>"
        f"<p>Calls made: {html.escape(str(payload.get(provider + '_calls_made') or 0))}. Succeeded: {html.escape(str(payload.get(provider + '_calls_succeeded') or 0))}. No results: {html.escape(str(payload.get(provider + '_no_results_count') or 0))}. Usage limit: {html.escape(str(payload.get(provider + '_usage_limit_reached_count') or 0))}. Runtime calls skipped: {html.escape(str(payload.get(provider + '_runtime_calls_skipped_count') or 0))}. Blocked by news: {html.escape(str(payload.get('sandbox_blocked_by_news_count') or 0))}.</p>"
        "<table><thead><tr><th>Ticker</th><th>Status</th><th>Events</th><th>Error</th></tr></thead>"
        f"<tbody>{rows}</tbody></table></main></body></html>"
    )


def _attempt_summary(attempts: list[dict[str, Any]]) -> str:
    parts = []
    for attempt in attempts:
        if not isinstance(attempt, dict):
            continue
        parts.append(f"{attempt.get('provider')}:{attempt.get('provider_status')}")
    return ", ".join(parts)
