"""News/catalyst gate for setup and sandbox eligibility."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .news_classifier import classify_event
from .news_config import NewsCatalystConfig
from .news_provider_router import fetch_news_for_tickers
from .news_types import NewsCatalystEvent, NewsCatalystSummary, utc_now


def build_news_gate(
    tickers: list[str],
    *,
    config: NewsCatalystConfig,
    provider_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    tickers = _dedupe_tickers(tickers)
    if not config.enabled:
        summaries = {
            ticker: NewsCatalystSummary(
                ticker=ticker,
                latest_news_checked=False,
                news_gate_status="unavailable",
                news_gate_reason="news catalyst check disabled",
                catalyst_risk_label="News Unavailable",
                catalyst_action="block_sandbox",
                news_lookback_hours=config.news_lookback_hours,
            )
            for ticker in tickers
        }
        return {"summaries": summaries, "events": {}, "diagnostics": [{"error_type": "news_check_disabled"}], "news_provider_calls_made": 0}
    fetched = fetch_news_for_tickers(tickers, config=config, provider_config=provider_config)
    routing = fetched.get("routing", {}) if isinstance(fetched.get("routing"), dict) else {}
    summaries: dict[str, NewsCatalystSummary] = {}
    events_out: dict[str, list[NewsCatalystEvent]] = {}
    for ticker in tickers:
        events = [classify_event(event) for event in fetched.get("events_by_ticker", {}).get(ticker, [])]
        for event in events:
            event.freshness_status = _event_freshness(event, config.freshness_max_hours)
        events_out[ticker] = events
        summaries[ticker] = summarize_ticker_news(ticker, events, config=config, routing=routing.get(ticker, {}))
    return {
        "summaries": summaries,
        "events": events_out,
        "diagnostics": fetched.get("diagnostics", []),
        "routing": routing,
        "news_provider_calls_made": fetched.get("news_provider_calls_made", 0),
    }


def summarize_ticker_news(
    ticker: str,
    events: list[NewsCatalystEvent],
    *,
    config: NewsCatalystConfig,
    routing: dict[str, Any] | None = None,
) -> NewsCatalystSummary:
    routing = routing or {}
    checked_at = utc_now()
    provider_status = str(routing.get("provider_status") or ("succeeded" if events else "unavailable"))
    provider_attempts = list(routing.get("providers_attempted") or [])
    provider_used = str(routing.get("provider_selected") or (events[0].provider if events else ""))
    source_mode = str(routing.get("news_source_mode") or _source_mode_from_status(provider_status))
    live_verified = bool(routing.get("live_news_verified"))
    for event in events:
        classify_event(event)
        if event.freshness_status in {"", "unknown"}:
            event.freshness_status = _event_freshness(event, config.freshness_max_hours)
    checked_successfully = provider_status in {"succeeded", "no_results", "cache_fresh"}
    if not events:
        if provider_status == "no_results":
            status = "passed" if config.allow_no_results_for_sandbox else "warning"
            action = "allow_sandbox" if config.allow_no_results_for_sandbox else "analysis_only"
            score = _catalyst_score(provider_status=provider_status, risk_label="No Recent Material News", status=status, action=action, severe_negative_count=0, positive_count=0, negative_count=0, uncertain_count=0)
            return NewsCatalystSummary(
                ticker=ticker,
                latest_news_checked=True,
                latest_news_checked_at=checked_at,
                news_provider_used=provider_used,
                news_lookback_hours=config.news_lookback_hours,
                catalyst_risk_label="No Recent Material News",
                catalyst_action=action,
                news_gate_status=status,
                news_gate_reason=f"{provider_used or 'Provider'} checked; no recent company news found in lookback window",
                provider_status=provider_status,
                provider_attempts=provider_attempts,
                news_source_mode=source_mode,
                live_news_verified=live_verified,
                **score,
            )
        if provider_status == "cache_fresh":
            status = "passed" if config.allow_no_results_for_sandbox else "warning"
            action = "allow_sandbox" if config.allow_no_results_for_sandbox else "analysis_only"
            score = _catalyst_score(provider_status=provider_status, risk_label="No Recent Material News", status=status, action=action, severe_negative_count=0, positive_count=0, negative_count=0, uncertain_count=0)
            return NewsCatalystSummary(
                ticker=ticker,
                latest_news_checked=True,
                latest_news_checked_at=checked_at,
                news_provider_used=provider_used,
                news_lookback_hours=config.news_lookback_hours,
                catalyst_risk_label="No Recent Material News",
                catalyst_action=action,
                news_gate_status=status,
                news_gate_reason="fresh news cache checked; no recent company news found in lookback window",
                provider_status=provider_status,
                provider_attempts=provider_attempts,
                news_source_mode=source_mode,
                live_news_verified=False,
                source_paths=[str(routing.get("source_path") or "")] if routing.get("source_path") else [],
                **score,
            )
        stale = provider_status == "cache_stale"
        score = _catalyst_score(provider_status=provider_status, risk_label="News Stale" if stale else "News Unavailable", status="stale" if stale else "unavailable", action="block_sandbox", severe_negative_count=0, positive_count=0, negative_count=0, uncertain_count=0)
        return NewsCatalystSummary(
            ticker=ticker,
            latest_news_checked=False,
            latest_news_checked_at=checked_at,
            news_provider_used=provider_used,
            news_lookback_hours=config.news_lookback_hours,
            catalyst_risk_label="News Stale" if stale else "News Unavailable",
            catalyst_action="block_sandbox" if (stale or config.block_sandbox_if_news_unavailable) else "analysis_only",
            news_gate_status="stale" if stale else "unavailable",
            news_gate_reason="only stale local news cache exists" if stale else _unavailable_reason(provider_attempts),
            provider_status=provider_status,
            provider_attempts=provider_attempts,
            news_source_mode=source_mode,
            live_news_verified=live_verified,
            **score,
        )
    fresh_events = [event for event in events if event.freshness_status == "fresh"]
    if not fresh_events and config.block_sandbox_if_news_stale:
        status = "stale"
        risk_label = "News Stale"
        action = "block_sandbox"
        reason = "latest provider/cache news is stale"
    else:
        status = "passed"
        risk_label = "Clear"
        action = "allow_sandbox"
        reason = "fresh news checked; no severe negative catalyst"
    material = [event for event in events if event.relevance_score >= 50 or event.severity in {"medium", "high", "severe"}]
    positive = [event for event in material if event.sentiment_label == "positive"]
    negative = [event for event in material if event.sentiment_label == "negative"]
    uncertain = [event for event in material if event.sentiment_label in {"uncertain", "mixed"}]
    severe_negative = [event for event in negative if event.severity == "severe"]
    if severe_negative and config.block_sandbox_on_severe_negative:
        status = "blocked"
        risk_label = "Severe Negative Catalyst"
        action = "block_sandbox"
        reason = f"severe negative catalyst detected: {severe_negative[0].category}"
    elif negative:
        risk_label = "Negative Catalyst"
        if config.news_risk_mode == "conservative":
            status = "warning"
            action = "manual_review_required"
            reason = f"negative catalyst requires manual review: {negative[0].category}"
    elif positive and uncertain:
        risk_label = "Mixed Catalyst"
        status = "warning" if config.downgrade_on_mixed_or_uncertain else status
        action = "analysis_only" if config.downgrade_on_mixed_or_uncertain else action
        reason = "mixed or uncertain catalyst context"
    elif positive:
        risk_label = "Positive Catalyst"
    elif uncertain:
        risk_label = "Mixed Catalyst"
        status = "warning" if config.news_risk_mode == "conservative" else status
        action = "analysis_only" if config.news_risk_mode == "conservative" else action
        reason = "uncertain catalyst requires manual review"
    latest = material[0] if material else events[0]
    provider = provider_used or latest.provider or (events[0].provider if events else "")
    top_headlines = [event.to_dict() for event in events[: config.email_max_headlines_per_ticker]]
    bullets = []
    for event in material[:3] or events[:2]:
        prefix = event.sentiment_label.title()
        source = f" ({event.source})" if event.source else ""
        bullets.append(f"{prefix}: {event.headline}{source}")
    score = _catalyst_score(
        provider_status=provider_status,
        risk_label=risk_label,
        status=status,
        action=action,
        severe_negative_count=len(severe_negative),
        positive_count=len(positive),
        negative_count=len(negative),
        uncertain_count=len(uncertain),
    )
    return NewsCatalystSummary(
        ticker=ticker,
        latest_news_checked=checked_successfully,
        latest_news_checked_at=checked_at,
        news_provider_used=provider,
        news_lookback_hours=config.news_lookback_hours,
        headline_count=len(events),
        material_headline_count=len(material),
        positive_catalyst_count=len(positive),
        negative_catalyst_count=len(negative),
        uncertain_catalyst_count=len(uncertain),
        severe_negative_count=len(severe_negative),
        latest_material_headline=latest.headline,
        catalyst_summary_bullets=bullets,
        catalyst_risk_label=risk_label,
        catalyst_action=action,
        news_gate_status=status,
        news_gate_reason=reason,
        provider_status=provider_status,
        provider_attempts=provider_attempts,
        news_source_mode=source_mode,
        live_news_verified=live_verified,
        source_paths=[str(routing.get("source_path") or "")] if routing.get("source_path") else [],
        top_headlines=top_headlines,
        **score,
    )


def apply_summary_to_candidate(
    candidate: dict[str, Any],
    summary: NewsCatalystSummary,
    *,
    allow_unavailable_override: bool = False,
    allow_severe_negative_override: bool = False,
) -> dict[str, Any]:
    data = summary.to_dict()
    candidate.update(data)
    candidate["latest_news"] = {
        "checked": summary.latest_news_checked,
        "checked_at": summary.latest_news_checked_at,
        "provider": summary.news_provider_used,
        "risk_label": summary.catalyst_risk_label,
        "gate_status": summary.news_gate_status,
        "gate_reason": summary.news_gate_reason,
        "top_headline": summary.latest_material_headline,
        "headlines": summary.top_headlines,
    }
    if summary.news_gate_status in {"passed"} and summary.catalyst_action == "allow_sandbox":
        candidate["sandbox_news_gate_passed"] = True
        candidate["sandbox_eligibility_impact"] = "news gate passed"
    elif summary.news_gate_status == "warning" and summary.catalyst_action == "allow_sandbox":
        candidate["sandbox_news_gate_passed"] = True
        candidate["sandbox_eligibility_impact"] = "news gate warning allowed"
    elif allow_unavailable_override and summary.news_gate_status in {"unavailable", "stale"}:
        candidate["sandbox_news_gate_passed"] = True
        candidate["sandbox_eligibility_impact"] = "news unavailable override enabled"
        candidate["allow_sandbox_with_news_unavailable"] = True
        candidate["sandbox_news_gate_override_used"] = True
    elif allow_severe_negative_override and summary.news_gate_status == "blocked" and summary.severe_negative_count > 0:
        candidate["sandbox_news_gate_passed"] = True
        candidate["sandbox_eligibility_impact"] = "severe negative news override enabled"
        candidate["allow_sandbox_with_severe_negative_news"] = True
        candidate["sandbox_news_gate_override_used"] = True
    else:
        candidate["sandbox_news_gate_passed"] = False
        candidate["sandbox_eligibility_impact"] = f"sandbox blocked by news gate: {summary.news_gate_reason}"
    return candidate


def _event_freshness(event: NewsCatalystEvent, max_hours: int) -> str:
    if not event.published_at:
        return "unknown"
    try:
        published = datetime.fromisoformat(str(event.published_at).replace("Z", "+00:00"))
        if published.tzinfo is None:
            published = published.replace(tzinfo=timezone.utc)
        age_hours = (datetime.now(timezone.utc) - published.astimezone(timezone.utc)).total_seconds() / 3600
    except Exception:
        return "unknown"
    return "fresh" if age_hours <= max_hours else "stale"


def _dedupe_tickers(tickers: list[str]) -> list[str]:
    seen: set[str] = set()
    output: list[str] = []
    for ticker in tickers:
        value = str(ticker or "").upper().strip()
        if not value or value in seen:
            continue
        seen.add(value)
        output.append(value)
    return output


def _source_mode_from_status(provider_status: str) -> str:
    if provider_status in {"succeeded", "no_results"}:
        return "live_provider"
    if provider_status == "cache_fresh":
        return "fresh_local_cache"
    if provider_status == "cache_stale":
        return "stale_local_cache"
    return "provider_unavailable"


def _unavailable_reason(provider_attempts: list[dict[str, Any]]) -> str:
    marketaux_skipped = any(
        str(item.get("provider") or "").replace("-", "_") == "marketaux"
        and str(item.get("provider_status") or "") == "marketaux_skipped_due_to_restricted_capability"
        for item in provider_attempts
        if isinstance(item, dict)
    )
    finnhub_unavailable = any(
        str(item.get("provider") or "").replace("-", "_") == "finnhub"
        and str(item.get("provider_status") or "") in {"not_configured", "rate_limited", "unauthorized", "failed", "timeout", "invalid_response"}
        for item in provider_attempts
        if isinstance(item, dict)
    )
    if marketaux_skipped and finnhub_unavailable:
        return "Marketaux restricted for current key/plan; Finnhub unavailable or not configured; sandbox blocked by news gate"
    if marketaux_skipped:
        return "Marketaux restricted for current key/plan; no fresh fallback provider/cache passed"
    return "all news providers failed, were unavailable, or returned restricted/rate-limited responses"


def _catalyst_score(
    *,
    provider_status: str,
    risk_label: str,
    status: str,
    action: str,
    severe_negative_count: int,
    positive_count: int,
    negative_count: int,
    uncertain_count: int,
) -> dict[str, Any]:
    score = 50.0
    boost = 0.0
    penalty = 0.0
    components: dict[str, Any] = {
        "provider_status": provider_status,
        "news_gate_status": status,
        "catalyst_action": action,
        "positive_catalyst_count": positive_count,
        "negative_catalyst_count": negative_count,
        "uncertain_catalyst_count": uncertain_count,
        "severe_negative_count": severe_negative_count,
    }
    reason = "checked news; no material negative catalyst"
    if positive_count:
        boost += 12.0 + min(13.0, positive_count * 4.0)
        reason = "positive catalyst support"
    if provider_status == "no_results":
        reason = "provider checked successfully; no material headlines"
    if uncertain_count:
        penalty += 8.0 + min(7.0, uncertain_count * 3.0)
        reason = "mixed or uncertain catalyst context"
    if negative_count:
        penalty += 18.0 + min(22.0, negative_count * 7.0)
        reason = "negative catalyst risk"
    if provider_status in {
        "unavailable",
        "usage_limit_reached",
        "restricted",
        "marketaux_skipped_due_to_restricted_capability",
        "rate_limited",
        "unauthorized",
        "failed",
        "timeout",
        "not_configured",
    }:
        penalty += 20.0
        reason = "latest news unavailable"
    if provider_status == "cache_stale" or status == "stale":
        penalty += 20.0
        reason = "only stale news cache available"
    if severe_negative_count or status == "blocked":
        penalty += 100.0
        reason = "severe negative catalyst blocks sandbox"
    score = max(0.0, min(100.0, score + boost - penalty))
    news_rank_adjustment = boost - penalty
    components.update({"base": 50.0, "boost": round(boost, 2), "penalty": round(penalty, 2)})
    return {
        "catalyst_score": round(score, 2),
        "catalyst_score_reason": reason,
        "catalyst_score_components": components,
        "news_rank_adjustment": round(news_rank_adjustment, 2),
        "catalyst_risk_penalty": round(penalty, 2),
        "catalyst_boost": round(boost, 2),
    }
