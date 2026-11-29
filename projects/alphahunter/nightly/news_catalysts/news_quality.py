"""Quality checks for news catalyst gate outputs."""

from __future__ import annotations

from typing import Any


def build_news_quality(payload: dict[str, Any]) -> dict[str, Any]:
    summaries = [summary.to_dict() if hasattr(summary, "to_dict") else summary for summary in payload.get("summaries", {}).values()]
    errors: list[str] = []
    warnings: list[str] = []
    if payload.get("provider_mode") == "live" and not payload.get("attempted"):
        errors.append("provider-mode live used but no news catalyst check was attempted")
    if summaries and all(not item.get("latest_news_checked") for item in summaries):
        warnings.append("all candidates have News Unavailable")
    budget_errors = [item for item in payload.get("diagnostics", []) if item.get("error_type") == "news_budget_exhausted"]
    if budget_errors:
        warnings.append("news provider budget exhausted before all candidates were checked")
    if any(item.get("provider_status") == "restricted" and item.get("success") for item in payload.get("diagnostics", [])):
        errors.append("provider restricted response was treated as a successful news result")
    routing = payload.get("provider_routing", {}) if isinstance(payload.get("provider_routing"), dict) else {}
    for item in routing.values():
        if not isinstance(item, dict):
            continue
        if item.get("news_source_mode") == "local_cache_no_call" and item.get("live_news_verified"):
            errors.append("local-cache/no-call mode was reported as live news verified")
            break
    if payload.get("attempted") and summaries and not payload.get("rerank"):
        errors.append("news catalyst check ran but rerank diagnostics are missing")
    if payload.get("attempted") and any("final_setup_score" not in item for item in payload.get("rerank", []) if isinstance(item, dict)):
        errors.append("setup final ranking ignores catalyst score fields")
    severe = [item.get("ticker") for item in summaries if int(item.get("severe_negative_count") or 0) > 0]
    if summaries and all(str(item.get("news_source_mode") or "").startswith("local") for item in summaries):
        warnings.append("all candidates are using local news cache")
    if summaries and all(item.get("news_gate_status") == "unavailable" for item in summaries):
        warnings.append("no live or fresh cached news provider was available")
    return {
        "status": "failed" if errors else "warning" if warnings else "passed",
        "errors": errors,
        "warnings": warnings,
        "tickers_checked": len(summaries),
        "latest_news_checked_count": sum(1 for item in summaries if item.get("latest_news_checked")),
        "sandbox_blocked_tickers": [item.get("ticker") for item in summaries if item.get("catalyst_action") == "block_sandbox"],
        "severe_negative_tickers": severe,
    }
