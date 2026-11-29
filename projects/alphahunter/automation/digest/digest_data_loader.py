"""Load AlphaHunter outputs into a normalized email digest bundle."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.automation.automation_config import resolve_path
from projects.alphahunter.nightly.production_hygiene import filter_fixture_records, write_hygiene_warnings

from .digest_types import (
    DigestAlert,
    DigestBacktestSnapshot,
    DigestCandidate,
    DigestDataBundle,
    DigestProviderQuality,
    DigestReviewItem,
    DigestStatus,
)


def load_digest_data(config: dict[str, Any]) -> DigestDataBundle:
    generated_at = _utc_now()
    inputs = config.get("input_files", {})
    warnings: list[str] = []
    errors: list[str] = []
    raw: dict[str, Any] = {}
    paths: dict[str, str] = {}

    for key, value in inputs.items():
        if not isinstance(value, str):
            continue
        path = resolve_path(value)
        paths[key] = str(path)
        raw[key] = _load_json(path, key, warnings, errors) if path.suffix == ".json" else _load_text(path, key, warnings)

    latest_report = _dict(raw.get("latest_report_json"))
    run_log = _dict(raw.get("run_log_json"))
    brain_top = _list(raw.get("brain_v2_top_25_json")) or _list(raw.get("top_25_json"))
    alert_summary = _dict(raw.get("alert_summary_json")) or _dict(_dict(raw.get("alerts_json")).get("summary"))
    alerts_payload = _dict(raw.get("alerts_json"))
    triage_summary = _dict(raw.get("triage_summary_json"))
    review_queue_payload = _list(raw.get("review_queue_json"))
    backtest_summary = _dict(raw.get("backtest_summary_json"))
    provider_summary = _dict(raw.get("provider_summary_json"))
    provider_validation = _dict(raw.get("provider_validation_json"))
    diagnostics = {str(item.get("ticker", "")).upper(): item for item in _list(raw.get("candidate_diagnostics_json")) if isinstance(item, dict)}

    candidates = [_candidate_from_record(record, idx + 1, diagnostics, paths) for idx, record in enumerate(brain_top)]
    review_queue = [_review_item_from_record(record) for record in review_queue_payload if isinstance(record, dict)]
    _merge_review_buckets(candidates, review_queue)
    alerts = [_alert_from_record(record) for record in _list(alerts_payload.get("alerts")) if isinstance(record, dict)]
    candidates, candidate_hygiene = filter_fixture_records(candidates, config=config, context="email_digest_candidates")
    review_queue, review_hygiene = filter_fixture_records(review_queue, config=config, context="email_digest_review_queue")
    alerts, alert_hygiene = filter_fixture_records(alerts, config=config, context="email_digest_alerts")
    raw_hygiene = _filter_raw_fixture_payloads(raw, config)
    for warning in candidate_hygiene + review_hygiene + alert_hygiene + raw_hygiene:
        warnings.append(warning["reason"])
    if candidate_hygiene or review_hygiene or alert_hygiene or raw_hygiene:
        write_hygiene_warnings(candidate_hygiene + review_hygiene + alert_hygiene + raw_hygiene)

    status = DigestStatus(
        generated_at=generated_at,
        scanner_status=_status_from_run_log(run_log),
        automation_status="digest_build",
        universe_scanned=_int(latest_report.get("tickers_scanned") or latest_report.get("universe_scanned")),
        candidates_scored=_int(latest_report.get("passed_filters") or latest_report.get("candidates_scored") or len(brain_top)),
        top_25_count=len(brain_top),
        alert_count=_int(alert_summary.get("unsuppressed_alerts") or alert_summary.get("total_alerts") or len(alerts)) or 0,
        critical_alert_count=_int(alert_summary.get("critical_count")) or 0,
        important_alert_count=_int(alert_summary.get("important_count")) or 0,
        review_queue_count=_int(triage_summary.get("review_queue_count") or len(review_queue)) or 0,
        provider_status=_provider_status(provider_summary, provider_validation),
        backtest_status="available" if backtest_summary else "missing",
        warnings=warnings.copy(),
        errors=errors.copy(),
    )

    return DigestDataBundle(
        generated_at=generated_at,
        status=status,
        alerts=alerts,
        review_queue=review_queue,
        candidates=candidates,
        backtest=_backtest_from_summary(backtest_summary),
        provider_quality=_provider_quality(provider_summary, provider_validation),
        raw=raw,
        report_paths=_report_links(paths),
        warnings=warnings,
        errors=errors,
    )


def _load_json(path: Path, key: str, warnings: list[str], errors: list[str]) -> Any:
    if not path.exists():
        warnings.append(f"missing optional input: {key}")
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        errors.append(f"malformed JSON for {key}: {type(exc).__name__}")
        return None


def _load_text(path: Path, key: str, warnings: list[str]) -> str | None:
    if not path.exists():
        warnings.append(f"missing optional input: {key}")
        return None
    return path.read_text(encoding="utf-8", errors="replace")


def _candidate_from_record(record: dict[str, Any], rank: int, diagnostics: dict[str, Any], paths: dict[str, str]) -> DigestCandidate:
    ticker = str(record.get("ticker", "")).upper()
    brain = _dict(record.get("brain_v2"))
    explanation = _dict(brain.get("explanation"))
    flags = _dict(brain.get("flags"))
    bucket_names = _bucket_names(record, brain, flags)
    diag = _dict(diagnostics.get(ticker))
    risk_flags = _list(record.get("risk_flags")) or _list(diag.get("main_risk_flags"))
    missing_data = _list(record.get("missing_data")) or _list(diag.get("missing_data"))
    reasons = _list(record.get("reasons")) or _list(brain.get("positive_drivers")) or _list(record.get("positive_drivers")) or _list(diag.get("main_positive_drivers"))
    score = _float(record.get("score"))
    score_breakdown = _dict(record.get("score_breakdown"))
    brain_score = _float(record.get("brain_v2_score") or record.get("brain_score") or brain.get("brain_v2_score") or score)
    confidence = _float(record.get("confidence") or brain.get("confidence") or diag.get("confidence"))
    data_quality = _float(record.get("data_quality") or diag.get("data_quality"))
    return DigestCandidate(
        ticker=ticker,
        company_name=str(record.get("company_name") or record.get("name") or diag.get("company_name") or ""),
        score=score,
        brain_v2_score=brain_score,
        confidence=confidence,
        confidence_percent=_percent(confidence),
        confidence_band=_confidence_band(confidence),
        confidence_explanation=_candidate_confidence_explanation(confidence, data_quality, risk_flags, missing_data),
        rank=_int(record.get("rank") or record.get("current_rank") or brain.get("current_rank") or brain.get("brain_v2_rank")) or rank,
        bucket_names=bucket_names,
        main_reason=str(explanation.get("score_change_summary") or reasons[0]) if reasons or explanation.get("score_change_summary") else "",
        main_risk=str(risk_flags[0]) if risk_flags else "",
        risk_flags=[str(item) for item in risk_flags],
        missing_data=[str(item) for item in missing_data],
        tailwind_category=record.get("tailwind_category"),
        score_change=_float(record.get("brain_score_change") or record.get("score_change") or brain.get("brain_score_change") or brain.get("score_change")),
        relative_volume=_float(record.get("relative_volume_30d") or record.get("relative_volume")),
        return_3m=_float(record.get("return_3m")),
        data_quality=data_quality,
        data_quality_percent=_percent(data_quality),
        signal_reliability_percent=_percent(data_quality or confidence),
        provider_quality_band=record.get("provider_quality_band") or score_breakdown.get("provider_quality_band") or diag.get("provider_quality_band"),
        source_paths={"brain_v2_top_25_json": paths.get("brain_v2_top_25_json", "")},
    )


def _bucket_names(record: dict[str, Any], brain: dict[str, Any], flags: dict[str, Any]) -> list[str]:
    buckets = [str(item) for item in _list(record.get("bucket_names"))]
    if brain.get("new_entrant") or record.get("new_entrant") or record.get("is_new_entrant"):
        buckets.append("new_entrants")
    if brain.get("score_gainer") or record.get("score_gainer"):
        buckets.append("rising_candidates")
    breakout = _dict(flags.get("breakout"))
    if breakout.get("fresh_breakout_candidate") or breakout.get("strong_breakout_candidate"):
        buckets.append("breakout_watch")
    volume = _dict(flags.get("volume"))
    if volume.get("relative_volume_high") or volume.get("relative_volume_extreme"):
        buckets.append("volume_surge_watch")
    earnings = _dict(flags.get("earnings"))
    if earnings.get("upcoming_earnings_within_14d"):
        buckets.append("upcoming_earnings_watch")
    seen: set[str] = set()
    deduped = []
    for bucket in buckets:
        if bucket not in seen:
            seen.add(bucket)
            deduped.append(bucket)
    return deduped


def _merge_review_buckets(candidates: list[DigestCandidate], review_queue: list[DigestReviewItem]) -> None:
    by_ticker = {item.ticker: item.bucket_names for item in review_queue}
    for candidate in candidates:
        merged = list(candidate.bucket_names)
        for bucket in by_ticker.get(candidate.ticker, []):
            if bucket not in merged:
                merged.append(bucket)
        candidate.bucket_names = merged


def _alert_from_record(record: dict[str, Any]) -> DigestAlert:
    return DigestAlert(
        ticker=str(record.get("ticker", "")).upper(),
        company_name=str(record.get("company_name") or ""),
        alert_type=str(record.get("alert_type") or ""),
        severity=str(record.get("severity") or "info"),
        priority_score=_float(record.get("priority_score")),
        title=str(record.get("title") or record.get("alert_type") or "Alert"),
        summary=str(record.get("summary") or ""),
        reason=str(record.get("reason") or ""),
        recommended_review_action=str(record.get("recommended_review_action") or "review_report"),
        source_paths=_dict(record.get("source_paths")),
    )


def _review_item_from_record(record: dict[str, Any]) -> DigestReviewItem:
    risk_flags = _list(record.get("risk_flags"))
    return DigestReviewItem(
        ticker=str(record.get("ticker", "")).upper(),
        company_name=str(record.get("company_name") or ""),
        priority_score=_float(record.get("priority_score")),
        reason=str(record.get("reason") or record.get("review_reason") or ""),
        bucket_names=[str(item) for item in _list(record.get("bucket_names"))],
        key_risk=str(risk_flags[0]) if risk_flags else "",
        recommended_review_action=str(record.get("recommended_review_action") or "review_report"),
        outcome_context=_dict(record.get("outcome_context")),
    )


def _backtest_from_summary(summary: dict[str, Any]) -> DigestBacktestSnapshot:
    return DigestBacktestSnapshot(
        strategy_count=_int(summary.get("strategy_count")) or 0,
        completed_candidate_windows=_int(summary.get("completed_candidate_windows")) or 0,
        pending_candidate_windows=_int(summary.get("pending_candidate_windows")) or 0,
        best_strategy_5d=_strategy_name(summary.get("best_strategy_5d")),
        best_strategy_21d=_strategy_name(summary.get("best_strategy_21d")),
        sample_size_warnings=[str(item) for item in _list(summary.get("sample_size_warnings"))],
        confidence_filter_summary=_dict(summary.get("confidence_filter_summary")),
        high_risk_filter_summary=_dict(summary.get("high_risk_filter_summary")),
    )


def _provider_quality(summary: dict[str, Any], validation: dict[str, Any]) -> DigestProviderQuality:
    providers_available = [str(item).lower() for item in _list(summary.get("providers_available"))]
    fallback_counts = _dict(summary.get("fallback_counts"))
    fallback_count = sum(_int(value) or 0 for value in fallback_counts.values())
    status = str(validation.get("validation_status") or validation.get("status") or "available" if summary else "missing")
    return DigestProviderQuality(
        primary_provider=str(summary.get("primary_provider") or "unknown"),
        fmp_status="present" if "fmp" in providers_available else "missing",
        fallback_count=fallback_count,
        missing_fundamentals_count=_int(validation.get("missing_fundamentals_count")) or 0,
        provider_conflict_count=_int(summary.get("provider_conflict_count") or validation.get("provider_conflict_count")) or 0,
        data_quality_distribution=_dict(summary.get("data_quality_distribution") or validation.get("data_quality_distribution")),
        status=status,
    )


def _report_links(paths: dict[str, str]) -> dict[str, str]:
    wanted = {
        "Main Report": "latest_report_md",
        "Alerts": "alerts_md",
        "News & Catalysts": "news_report_md",
        "Directional Signals": "directional_signal_report_md",
        "Directional Signal Diagnostics": "directional_signal_diagnostics_md",
        "Signal Calibration": "signal_calibration_report_md",
        "Sector Watchlists": "sector_watchlist_md",
        "Data Freshness": "freshness_md",
        "Technical Indicators": "technical_report_md",
        "Technical / Directional Alignment": "technical_alignment_md",
        "Technical Performance": "technical_performance_md",
        "Technical Calibration Suggestions": "technical_calibration_suggestions_md",
        "Research Plans": "research_plans_html",
        "Research Plan Validation": "research_plan_validation_html",
        "Research Plan Quality": "research_plan_quality_html",
        "Research Setup Quality": "research_setup_quality_html",
        "Core 50 Watchlist": "core_watchlist_html",
        "S&P 500 Top 5": "sp500_top5_html",
        "S&P 500 Top Picks": "sp500_top_picks_html",
        "S&P 500 Top Movers": "sp500_movers_html",
        "S&P 500 Movers Summary": "sp500_movers_summary_json",
        "Live Market Gainers": "live_market_gainers_json",
        "Live S&P 500 Gainers": "live_sp500_gainers_json",
        "Live Gainer Diagnostics": "live_gainer_diagnostics_html",
        "S&P 500 Pick Gate Diagnostics": "sp500_pick_gate_diagnostics_html",
        "Emerging Leaders": "emerging_leaders_html",
        "Emerging Leader Diagnostics": "emerging_leader_diagnostics_html",
        "Emerging Leader Quality": "emerging_quality_html",
        "Triage": "triage_report_md",
        "Outcomes": "outcome_report_md",
        "Backtest": "backtest_report_md",
        "Provider Validation": "provider_validation_md",
        "Calibration": "calibration_report_md",
    }
    return {label: paths[key] for label, key in wanted.items() if paths.get(key)}


def _status_from_run_log(run_log: dict[str, Any]) -> str:
    if not run_log:
        return "unknown"
    if run_log.get("status"):
        return str(run_log["status"])
    if run_log.get("errors"):
        return "partial"
    return "ok"


def _filter_raw_fixture_payloads(raw: dict[str, Any], config: dict[str, Any]) -> list[dict[str, Any]]:
    warnings: list[dict[str, Any]] = []
    list_specs = [
        ("directional_signals_json", "signals", "email_digest_directional_signals"),
        ("catalysts_json", "catalysts", "email_digest_catalysts"),
        ("sector_watchlist_json", "items", "email_digest_sector_watchlists"),
        ("technical_signals_json", "signals", "email_digest_technical_signals"),
        ("technical_signals_json", "composites", "email_digest_technical_composites"),
        ("technical_indicators_json", "indicators", "email_digest_technical_indicators"),
        ("research_plans_json", "cards", "email_digest_research_plans"),
        ("core_watchlist_json", "selected", "email_digest_core_watchlist_selected"),
        ("core_watchlist_json", "records", "email_digest_core_watchlist_records"),
        ("sp500_top5_json", "top5", "email_digest_sp500_top5"),
        ("sp500_top_picks_json", "top5", "email_digest_sp500_top_picks"),
        ("sp500_movers_json", "movers", "email_digest_sp500_movers"),
        ("live_market_gainers_json", "gainers", "email_digest_live_market_gainers"),
        ("live_sp500_gainers_json", "gainers", "email_digest_live_sp500_gainers"),
        ("emerging_leaders_json", "emerging_leaders", "email_digest_emerging_leaders"),
        ("emerging_leaders_json", "pending_candidates", "email_digest_emerging_pending"),
    ]
    for raw_key, list_key, context in list_specs:
        payload = raw.get(raw_key)
        if isinstance(payload, dict) and isinstance(payload.get(list_key), list):
            filtered, hygiene = filter_fixture_records(payload[list_key], config=config, context=context)
            payload[list_key] = filtered
            warnings.extend(hygiene)
    sector_payload = raw.get("sector_watchlist_json")
    if isinstance(sector_payload, dict) and isinstance(sector_payload.get("sectors"), list):
        for sector in sector_payload["sectors"]:
            if isinstance(sector, dict) and isinstance(sector.get("items"), list):
                filtered, hygiene = filter_fixture_records(sector["items"], config=config, context="email_digest_sector_watchlist_sector")
                sector["items"] = filtered
                warnings.extend(hygiene)
    return warnings


def _provider_status(summary: dict[str, Any], validation: dict[str, Any]) -> str:
    if validation.get("validation_status"):
        return str(validation["validation_status"])
    if summary:
        return "available"
    return "missing"


def _strategy_name(value: Any) -> str | None:
    if isinstance(value, dict):
        return value.get("strategy_name") or value.get("name")
    if value:
        return str(value)
    return None


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _float(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _int(value: Any) -> int | None:
    try:
        if value is None or value == "":
            return None
        return int(value)
    except (TypeError, ValueError):
        return None


def _confidence_band(value: float | None) -> str | None:
    if value is None:
        return None
    if value >= 0.85:
        return "high"
    if value >= 0.65:
        return "medium"
    if value >= 0.40:
        return "low"
    return "very_low"


def _percent(value: float | None) -> float | None:
    if value is None:
        return None
    return round(value * 100, 1) if value <= 1 else round(value, 1)


def _candidate_confidence_explanation(
    confidence: float | None,
    data_quality: float | None,
    risk_flags: list[Any],
    missing_data: list[Any],
) -> str:
    reasons: list[str] = []
    if any("partial_data" in str(flag) for flag in risk_flags):
        reasons.append("partial data warning")
    if missing_data:
        reasons.append("missing data noted")
    if data_quality is not None:
        reasons.append("provider data fresh" if data_quality >= 0.75 else "provider data quality mixed")
    if confidence is not None and confidence < 0.7:
        reasons.append("medium confidence")
    return ", ".join(reasons) if reasons else "provider data available"


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
