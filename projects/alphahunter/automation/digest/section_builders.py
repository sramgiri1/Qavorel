"""Build compact digest sections from normalized AlphaHunter data."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from projects.alphahunter.nightly.ready_to_enter.ready_gate import apply_ready_gate, write_actionability_diagnostics, write_ready_gate_diagnostics

from .digest_types import DigestCandidate, DigestDataBundle, DigestSection


def build_sections(bundle: DigestDataBundle, config: dict[str, Any]) -> list[DigestSection]:
    enabled = config.get("sections", {})
    sections: list[DigestSection] = []
    ready_gate_payloads: dict[str, dict[str, Any]] = {}
    maybe_add(sections, enabled, "status", build_status_section(bundle))
    sections.append(build_executive_summary_section(bundle, config))
    maybe_add(sections, enabled, "directional_signals", build_directional_signals_section(bundle, _limit(config, "max_directional_signals", 12)))
    if config.get("_directional_signals_enabled") and not config.get("_include_directional_signals_in_email"):
        sections.append(build_directional_signal_note_section())
    if config.get("_core_watchlist_enabled") or enabled.get("core_watchlist_show_without_mode", False):
        maybe_add(sections, enabled, "core_watchlist", build_core_watchlist_section(bundle, config))
    if config.get("_sp500_nightly_enabled"):
        sections.append(build_sp500_movers_section(bundle, config))
    if config.get("_sp500_top5_enabled"):
        section = build_sp500_top5_section(bundle, config)
        sections.append(section)
        payload = section.summary.pop("_ready_gate_payload", None)
        if isinstance(payload, dict):
            ready_gate_payloads["sp500_ready_setup"] = payload
    if config.get("_emerging_leaders_enabled") and not config.get("_disable_emerging_leaders"):
        section = build_emerging_leaders_section(bundle, config)
        sections.append(section)
        payload = section.summary.pop("_ready_gate_payload", None)
        if isinstance(payload, dict):
            ready_gate_payloads["emerging_ready_entry"] = payload
    maybe_add(sections, enabled, "research_plans", build_research_plans_section(bundle, config))
    maybe_add(sections, enabled, "sector_watchlists", build_sector_watchlists_section(bundle, config))
    maybe_add(sections, enabled, "review_queue", build_review_queue_section(bundle, _limit(config, "max_review_queue_items", 8)))
    maybe_add(sections, enabled, "smart_alerts", build_alerts_section(bundle, _limit(config, "max_alerts", 7)))
    maybe_add(sections, enabled, "provider_quality", build_freshness_provider_quality_section(bundle))
    maybe_add(sections, enabled, "technical_confirmation", build_technical_confirmation_section(bundle))
    maybe_add(sections, enabled, "technical_performance", build_technical_performance_section(bundle))
    maybe_add(sections, enabled, "news_catalysts", build_news_catalysts_section(bundle, _limit(config, "max_news_catalysts", 8)))
    maybe_add(sections, enabled, "high_risk", build_high_risk_section(bundle, _limit(config, "max_high_risk", 5)))
    broker_section = build_broker_readiness_section(bundle)
    if broker_section.summary.get("enabled") or broker_section.summary.get("mode") not in {None, "", "disabled", "missing"}:
        maybe_add(sections, enabled, "broker_readiness", broker_section)
    if config.get("_directional_signals_enabled") and config.get("_include_directional_signals_in_email"):
        sections.append(build_blocked_signals_section(bundle))
    maybe_add(sections, enabled, "weak_outcomes", build_weak_outcomes_section(bundle, _limit(config, "max_weak_outcomes", 5)))
    maybe_add(sections, enabled, "backtest_snapshot", build_backtest_section(bundle))
    maybe_add(sections, enabled, "full_report_links", build_links_section(bundle))
    if ready_gate_payloads:
        output_paths = write_ready_gate_diagnostics(sections=ready_gate_payloads)
        actionability_paths = write_actionability_diagnostics(sections=ready_gate_payloads)
        for section in sections:
            if section.section_id in {"sp500_top5", "emerging_leaders"}:
                section.summary["ready_gate_diagnostics_paths"] = output_paths
                section.summary["actionability_diagnostics_paths"] = actionability_paths
    return sections


def maybe_add(sections: list[DigestSection], enabled: dict[str, bool], key: str, section: DigestSection) -> None:
    if enabled.get(key, True):
        sections.append(section)


def _strict_investment_ready_email(config: dict[str, Any]) -> bool:
    actionability = config.get("actionable_email") if isinstance(config.get("actionable_email"), dict) else {}
    investment = config.get("investment_ready_email") if isinstance(config.get("investment_ready_email"), dict) else {}
    gate = actionability if actionability else investment
    if not gate.get("enabled", False):
        return False
    if config.get("_allow_partial_ready_email"):
        return False
    return bool(gate.get("strict_requested_count", True) and gate.get("block_email_if_count_not_met", True))


def build_status_section(bundle: DigestDataBundle) -> DigestSection:
    status = bundle.status.to_dict()
    status["badge"] = _status_badge(status.get("scanner_status"), status.get("errors"))
    return DigestSection(
        section_id="status",
        title="Scanner Status",
        kind="status",
        summary=status,
        empty_message="Scanner status is unavailable.",
    )


def build_executive_summary_section(bundle: DigestDataBundle, config: dict[str, Any]) -> DigestSection:
    signal_summary = _directional_summary(bundle)
    counts = signal_summary.get("signal_counts", {}) if isinstance(signal_summary, dict) else {}
    backtest = bundle.backtest.to_dict()
    provider = bundle.provider_quality.to_dict()
    raw_signal_payload = bundle.raw.get("directional_signals_json") if isinstance(bundle.raw.get("directional_signals_json"), dict) else {}
    return DigestSection(
        section_id="executive_summary",
        title="Today's Summary",
        kind="executive_summary",
        summary={
            "scanner_status": bundle.status.scanner_status,
            "provider_status": bundle.status.provider_status,
            "provider_display_status": _provider_display_status(bundle.status.provider_status),
            "fmp_usage_mode": "local outputs only" if raw_signal_payload.get("cache_only_mode", True) else "live used",
            "directional_signals_enabled": bool(signal_summary.get("enabled")),
            "universe_scanned": bundle.status.universe_scanned,
            "candidates_scored": bundle.status.candidates_scored,
            "review_queue_count": bundle.status.review_queue_count,
            "important_alert_count": bundle.status.important_alert_count + bundle.status.critical_alert_count,
            "total_alert_count": _alert_breakdown(bundle).get("total", bundle.status.alert_count),
            "critical_alert_count": _alert_breakdown(bundle).get("critical", 0),
            "critical_or_important_alert_count": _alert_breakdown(bundle).get("critical", 0) + _alert_breakdown(bundle).get("important", 0),
            "watch_info_alert_count": _alert_breakdown(bundle).get("watch_info", 0),
            "strong_buy_count": counts.get("STRONG_BUY", 0),
            "buy_count": counts.get("BUY", 0),
            "sell_review_count": counts.get("SELL_REVIEW", 0),
            "sell_count": counts.get("SELL", 0),
            "data_blocked_count": counts.get("DATA_BLOCKED", 0),
            "data_quality_warning_count": counts.get("DATA_BLOCKED", 0) + counts.get("NEEDS_REVIEW", 0),
            "backtest_status": bundle.status.backtest_status,
            "backtest_completed_windows": backtest.get("completed_candidate_windows", 0),
            "backtest_pending_windows": backtest.get("pending_candidate_windows", 0),
            "fmp_status": provider.get("fmp_status"),
            "critical_stale_candidate_count": _freshness_summary(bundle).get("critical_stale_candidate_count", 0),
            "optional_unknown_candidate_count": _freshness_summary(bundle).get("optional_unknown_candidate_count", 0),
            "news_unknown_candidate_count": _freshness_summary(bundle).get("news_unknown_candidate_count", 0),
            "signal_blocking_stale_candidate_count": _freshness_summary(bundle).get(
                "signal_blocking_stale_candidate_count",
                _freshness_summary(bundle).get("critical_stale_candidate_count", 0),
            ),
            "freshness_status": _freshness_summary(bundle).get("freshness_status", "unknown"),
        },
    )


def build_alerts_section(bundle: DigestDataBundle, limit: int = 7) -> DigestSection:
    alerts = sorted(bundle.alerts, key=lambda item: (_severity_rank(item.severity), item.priority_score or 0), reverse=True)
    return DigestSection(
        section_id="smart_alerts",
        title="Smart Alerts",
        kind="alerts",
        items=[alert.to_dict() for alert in alerts[:limit]],
        summary=_alert_breakdown(bundle),
        empty_message="No critical or important alerts triggered. Lower-priority watch alerts may still exist in the full Alerts report.",
    )


def build_review_queue_section(bundle: DigestDataBundle, limit: int = 8) -> DigestSection:
    items = sorted(bundle.review_queue, key=lambda item: item.priority_score or 0, reverse=True)
    signals_by_ticker = _directional_signal_by_ticker(bundle)
    candidates_by_ticker = {candidate.ticker: candidate for candidate in bundle.candidates}
    enriched = []
    for item in items[:limit]:
        payload = item.to_dict()
        signal = signals_by_ticker.get(item.ticker, {})
        candidate = candidates_by_ticker.get(item.ticker)
        payload["directional_signal"] = signal.get("signal")
        payload["score"] = signal.get("brain_v2_score") if signal else (candidate.brain_v2_score if candidate else None)
        payload["confidence"] = signal.get("confidence") if signal else (candidate.confidence if candidate else None)
        payload["confidence_percent"] = _percent_value(payload.get("confidence"))
        payload["confidence_band"] = _confidence_band(payload.get("confidence"))
        payload["confidence_explanation"] = _confidence_explanation(signal, candidate)
        payload["data_quality_percent"] = _percent_value(signal.get("data_quality") if signal else (candidate.data_quality if candidate else None))
        payload["signal_reliability_percent"] = _percent_value(
            signal.get("data_reliability_score") if signal else (candidate.signal_reliability_percent if candidate else None)
        )
        payload["why_review_now"] = _review_reason(payload, signal, candidate)
        payload["positive_drivers"] = signal.get("positive_drivers", []) if signal else _candidate_positive_drivers(candidate)
        payload["risk_flags"] = signal.get("risk_flags", []) if signal else (candidate.risk_flags if candidate else [])
        payload["data_quality_note"] = _data_quality_note(signal, candidate)
        enriched.append(payload)
    return DigestSection(
        section_id="review_queue",
        title="Review First",
        kind="review_queue",
        items=enriched,
        summary={"total": len(bundle.review_queue)},
        empty_message="No review queue items were available.",
    )


def build_news_catalysts_section(bundle: DigestDataBundle, limit: int = 8) -> DigestSection:
    payload = bundle.raw.get("catalysts_json")
    catalysts = payload.get("catalysts", []) if isinstance(payload, dict) else payload if isinstance(payload, list) else []
    if not isinstance(catalysts, list):
        catalysts = []
    catalysts = [item for item in catalysts if isinstance(item, dict)]
    catalysts.sort(
        key=lambda item: (
            bool(item.get("manual_review_required")),
            item.get("materiality_score") or 0,
            abs(item.get("catalyst_score_impact") or 0) + abs(item.get("risk_score_impact") or 0),
        ),
        reverse=True,
    )
    summary = bundle.raw.get("news_summary_json") if isinstance(bundle.raw.get("news_summary_json"), dict) else {}
    news_message = _news_status_message(summary, bool(catalysts))
    return DigestSection(
        section_id="news_catalysts",
        title="News & Catalysts",
        kind="news_catalysts",
        items=catalysts[:limit],
        summary={
            "catalyst_count": summary.get("catalyst_count", len(catalysts)),
            "positive_catalyst_count": summary.get("positive_catalyst_count", 0),
            "risk_catalyst_count": summary.get("risk_catalyst_count", 0),
            "manual_review_count": summary.get("manual_review_count", 0),
            "news_status_message": news_message,
        },
        empty_message=news_message,
    )


def build_directional_signals_section(bundle: DigestDataBundle, limit: int = 12) -> DigestSection:
    payload = bundle.raw.get("directional_signals_json")
    signals = payload.get("signals", []) if isinstance(payload, dict) else []
    if not isinstance(signals, list):
        signals = []
    signals = [_enrich_signal_digest_fields(item) for item in signals if isinstance(item, dict)]
    signals.sort(key=lambda item: (_signal_rank(str(item.get("signal") or "")), item.get("rank") or 999, -(item.get("brain_v2_score") or 0)))
    summary = bundle.raw.get("directional_signal_summary_json") if isinstance(bundle.raw.get("directional_signal_summary_json"), dict) else {}
    if not summary and isinstance(payload, dict):
        summary = payload.get("summary", {}) if isinstance(payload.get("summary"), dict) else {}
    main_signals = []
    data_blocked_seen = 0
    for item in signals:
        if item.get("signal") == "DATA_BLOCKED":
            data_blocked_seen += 1
            if data_blocked_seen > 3:
                continue
        main_signals.append(item)
        if len(main_signals) >= limit:
            break
    return DigestSection(
        section_id="directional_signals",
        title="Directional Signals",
        kind="directional_signals",
        items=main_signals,
        summary={
            "enabled": bool(summary.get("enabled") or (payload or {}).get("enabled")) if isinstance(payload, dict) else False,
            "signal_counts": summary.get("signal_counts", {}) if isinstance(summary, dict) else {},
            "candidate_count": summary.get("candidate_count", len(signals)) if isinstance(summary, dict) else len(signals),
            "diagnostics_path": bundle.report_paths.get("Directional Signal Diagnostics"),
            "report_path": bundle.report_paths.get("Directional Signals"),
            "calibration_v2": _calibration_summary(bundle),
            "compact_groups": _compact_directional_groups(signals),
            "data_blocked_count": (summary.get("signal_counts", {}) if isinstance(summary.get("signal_counts"), dict) else {}).get(
                "DATA_BLOCKED",
                sum(1 for item in signals if item.get("signal") == "DATA_BLOCKED"),
            ),
        },
        empty_message="Directional signals were not generated for this digest.",
    )


def build_blocked_signals_section(bundle: DigestDataBundle) -> DigestSection:
    summary = _directional_summary(bundle)
    counts = summary.get("signal_counts", {}) if isinstance(summary, dict) else {}
    payload = bundle.raw.get("directional_signals_json") if isinstance(bundle.raw.get("directional_signals_json"), dict) else {}
    signals = [item for item in payload.get("signals", []) if isinstance(item, dict) and item.get("signal") == "DATA_BLOCKED"]
    diagnostics = bundle.raw.get("directional_signal_diagnostics_json")
    if not isinstance(diagnostics, list):
        diagnostics = payload.get("input_diagnostics", []) if isinstance(payload.get("input_diagnostics"), list) else []
    reasons: dict[str, int] = {}
    for item in diagnostics:
        reason = item.get("data_blocked_reason") if isinstance(item, dict) else None
        if reason:
            reasons[str(reason)] = reasons.get(str(reason), 0) + 1
    return DigestSection(
        section_id="data_quality_blocked",
        title="Data Quality / Blocked Signals",
        kind="data_quality_blocked",
        items=signals[:8],
        summary={
            "data_blocked_count": counts.get("DATA_BLOCKED", len(signals)),
            "top_blocked_reasons": reasons,
            "diagnostics_path": bundle.report_paths.get("Directional Signal Diagnostics"),
            "recommended_fix": "Regenerate signals from current local scanner outputs, then inspect diagnostics if blocked records remain.",
        },
        empty_message="No data-blocked directional signals were present.",
    )


def build_directional_signal_note_section() -> DigestSection:
    return DigestSection(
        section_id="directional_signal_note",
        title="Directional Signals",
        kind="directional_signal_note",
        summary={"message": "Directional signals generated locally but omitted from email."},
    )


def build_new_entrants_section(bundle: DigestDataBundle, limit: int = 5) -> DigestSection:
    candidates = _candidates_by_bucket(bundle.candidates, "new")
    return _candidate_section("new_entrants", "New Entrants", candidates[:limit], "No new entrants were available.")


def build_rising_candidates_section(bundle: DigestDataBundle, limit: int = 5) -> DigestSection:
    candidates = [candidate for candidate in bundle.candidates if (candidate.score_change or 0) > 0 or _has_bucket(candidate, "rising")]
    candidates.sort(key=lambda item: item.score_change or 0, reverse=True)
    return _candidate_section("rising_candidates", "Rising Candidates", candidates[:limit], "No candidates met the configured rising-score threshold today.")


def build_confirmed_watchlist_section(bundle: DigestDataBundle, limit: int = 5) -> DigestSection:
    candidates = [
        candidate
        for candidate in _candidates_by_bucket(bundle.candidates, "confirmed")
        if not (_has_bucket(candidate, "new") and not _confirmed_history(candidate))
    ]
    section = _candidate_section("confirmed_watchlist", "Confirmed Watchlist", candidates[:limit], "No confirmed watchlist candidates were available.")
    for item in section.items:
        if "new entrant" in str(item.get("main_reason") or "").lower():
            item["main_reason"] = "Maintained scanner status across repeated watchlist appearances."
    return section


def build_high_risk_section(bundle: DigestDataBundle, limit: int = 5) -> DigestSection:
    candidates = [
        candidate
        for candidate in bundle.candidates
        if _has_bucket(candidate, "high_risk")
        or len(candidate.risk_flags) >= 2
        or _has_risk_section_flag(candidate.risk_flags)
        or (candidate.confidence is not None and candidate.confidence < 0.65)
    ]
    signals_by_ticker = _directional_signal_by_ticker(bundle)
    items = []
    for candidate in candidates[:limit]:
        signal = signals_by_ticker.get(candidate.ticker, {})
        payload = asdict(candidate)
        payload["directional_signal"] = signal.get("signal")
        payload["main_reason"] = _risk_specific_reason(candidate, signal)
        payload["confidence_explanation"] = _confidence_explanation(signal, candidate)
        payload["signal_reliability_percent"] = _percent_value(signal.get("data_reliability_score") or candidate.signal_reliability_percent)
        items.append(payload)
    return DigestSection(
        section_id="high_risk",
        title="High-Risk / Low-Confidence",
        kind="candidates",
        items=items,
        summary={"total": len(candidates)},
        empty_message="No high-risk candidates were available.",
    )


def build_weak_outcomes_section(bundle: DigestDataBundle, limit: int = 5) -> DigestSection:
    raw_queue = [item for item in bundle.review_queue if any("weak_outcome" in bucket for bucket in item.bucket_names)]
    items = [item.to_dict() for item in raw_queue[:limit]]
    return DigestSection(
        section_id="weak_outcomes",
        title="Weak Outcome Warnings",
        kind="review_queue",
        items=items,
        summary={"total": len(raw_queue)},
        empty_message="No weak outcome warnings were available.",
    )


def build_upcoming_earnings_section(bundle: DigestDataBundle, limit: int = 5) -> DigestSection:
    triage_report = bundle.raw.get("triage_report_json") if isinstance(bundle.raw.get("triage_report_json"), dict) else {}
    buckets = triage_report.get("buckets", {}) if isinstance(triage_report, dict) else {}
    items = buckets.get("upcoming_earnings_watch", []) if isinstance(buckets, dict) else []
    if not isinstance(items, list):
        items = []
    if not items:
        items = [item.to_dict() for item in bundle.review_queue if any("upcoming_earnings" in bucket for bucket in item.bucket_names)]
    if not items:
        items = [candidate.to_dict() for candidate in bundle.candidates if _has_bucket(candidate, "upcoming_earnings")]
    return DigestSection(
        section_id="upcoming_earnings",
        title="Upcoming Earnings Watch",
        kind="generic",
        items=items[:limit],
        summary={"total": len(items)},
        empty_message="No upcoming earnings watch items were available.",
    )


def build_backtest_section(bundle: DigestDataBundle) -> DigestSection:
    return DigestSection(
        section_id="backtest_snapshot",
        title="Lightweight Backtest Snapshot",
        kind="backtest",
        summary=bundle.backtest.to_dict(),
        empty_message="Backtest snapshot is unavailable.",
    )


def build_technical_confirmation_section(bundle: DigestDataBundle) -> DigestSection:
    summary = bundle.raw.get("technical_summary_json") if isinstance(bundle.raw.get("technical_summary_json"), dict) else {}
    signals_payload = bundle.raw.get("technical_signals_json") if isinstance(bundle.raw.get("technical_signals_json"), dict) else {}
    alignment_payload = bundle.raw.get("technical_alignment_json") if isinstance(bundle.raw.get("technical_alignment_json"), dict) else {}
    composites = signals_payload.get("composites", []) if isinstance(signals_payload, dict) else []
    if not isinstance(composites, list):
        composites = []
    rows = [item for item in composites if isinstance(item, dict)]
    rows.sort(key=lambda item: (_technical_label_rank(str(item.get("technical_confirmation_label") or "")), -(item.get("technical_composite_score") or 0)))
    clean = [
        item
        for item in rows
        if item.get("technical_confirmation_label") in {"Strong Technical Confirmation", "Positive Technical Confirmation"}
        and item.get("technical_confirmation_subtype") == "Clean"
    ]
    risks = [
        item
        for item in rows
        if item.get("technical_confirmation_label") in {"Overextended Risk", "Deterioration Risk", "Weak Technical Setup"}
        or item.get("technical_confirmation_subtype") == "With Risk"
        or item.get("technical_conflict_count")
    ]
    risks.sort(key=lambda item: (-(item.get("volatility_risk_score") or 0), -(item.get("technical_composite_score") or 0)))
    return DigestSection(
        section_id="technical_confirmation",
        title="Technical Confirmation",
        kind="technical_confirmation",
        items=rows[:10],
        summary={
            "enabled": summary.get("enabled", bool(summary)),
            "mode": summary.get("mode", "shadow"),
            "ta_available": summary.get("ta_available"),
            "provider_calls_made": summary.get("provider_calls_made", 0),
            "local_only_mode": summary.get("local_only_mode", True),
            "strong_technical_confirmation_count": summary.get("strong_technical_confirmation_count", 0),
            "strong_clean_confirmation_count": summary.get("strong_clean_confirmation_count", 0),
            "positive_clean_confirmation_count": summary.get("positive_clean_confirmation_count", 0),
            "positive_with_risk_count": summary.get("positive_with_risk_count", 0),
            "positive_technical_confirmation_count": summary.get("positive_technical_confirmation_count", 0),
            "mixed_technical_setup_count": summary.get("mixed_technical_setup_count", 0),
            "weak_technical_setup_count": summary.get("weak_technical_setup_count", 0),
            "overextended_risk_count": summary.get("overextended_risk_count", 0),
            "technical_conflict_count": summary.get("technical_conflict_count", 0),
            "technical_directional_conflict_count": summary.get("technical_directional_conflict_count", alignment_payload.get("technical_directional_conflict_count", 0)),
            "insufficient_history_count": summary.get("insufficient_history_count", 0),
            "report_path": bundle.report_paths.get("Technical Indicators"),
            "alignment_report_path": bundle.report_paths.get("Technical / Directional Alignment"),
            "top_clean_confirmations": [
                {"ticker": item.get("ticker"), "technical_composite_score": item.get("technical_composite_score")}
                for item in clean[:3]
            ],
            "top_technical_risks": [
                {
                    "ticker": item.get("ticker"),
                    "technical_confirmation_label": item.get("technical_confirmation_label"),
                    "technical_confirmation_subtype": item.get("technical_confirmation_subtype"),
                    "technical_composite_score": item.get("technical_composite_score"),
                    "volatility_risk_score": item.get("volatility_risk_score"),
                    "technical_signal_summary": item.get("technical_signal_summary"),
                }
                for item in risks[:3]
            ],
        },
        empty_message="Technical indicators unavailable: install ta==0.11.0 or run technical-only mode.",
    )


def build_technical_performance_section(bundle: DigestDataBundle) -> DigestSection:
    summary = bundle.raw.get("technical_performance_summary_json") if isinstance(bundle.raw.get("technical_performance_summary_json"), dict) else {}
    return DigestSection(
        section_id="technical_performance",
        title="Technical Performance Snapshot",
        kind="technical_performance",
        summary={
            "enabled": summary.get("enabled", bool(summary)),
            "mode": summary.get("mode", "local_outputs_only"),
            "events_total": summary.get("events_total", 0),
            "events_added_this_run": summary.get("events_added_this_run", 0),
            "completed_windows": summary.get("completed_windows", 0),
            "pending_windows": summary.get("pending_windows", 0),
            "unavailable_windows": summary.get("unavailable_windows", 0),
            "strongest_completed_cohort": summary.get("strongest_completed_cohort"),
            "weakest_completed_cohort": summary.get("weakest_completed_cohort"),
            "largest_drawdown_cohort": summary.get("largest_drawdown_cohort"),
            "limited_sample_warnings": summary.get("limited_sample_warnings", []),
            "calibration_suggestion_count": summary.get("calibration_suggestion_count", 0),
            "provider_calls_made": summary.get("provider_calls_made", 0),
            "report_path": bundle.report_paths.get("Technical Performance"),
            "suggestions_path": bundle.report_paths.get("Technical Calibration Suggestions"),
        },
        empty_message="Technical performance tracking has not run yet.",
    )


def build_research_plans_section(bundle: DigestDataBundle, config: dict[str, Any]) -> DigestSection:
    payload = bundle.raw.get("research_plans_json") if isinstance(bundle.raw.get("research_plans_json"), dict) else {}
    summary = bundle.raw.get("research_plan_summary_json") if isinstance(bundle.raw.get("research_plan_summary_json"), dict) else payload.get("summary", {})
    cards = payload.get("cards", []) if isinstance(payload, dict) else []
    cards = [card for card in cards if isinstance(card, dict)]
    priority = {"STRONG_BUY": 0, "BUY": 1, "SELL_REVIEW": 2, "WATCH": 3, "NEEDS_REVIEW": 4, "AVOID": 5, "DATA_BLOCKED": 6}
    cards.sort(
        key=lambda card: (
            0 if card.get("plan_status") == "generated" else 1,
            priority.get(str(card.get("signal") or ""), 99),
            _plan_status_rank(card.get("plan_status_detail")),
            -(card.get("reward_risk_target_2") or 0),
        )
    )
    email_cards = [card for card in cards if card.get("plan_status") == "generated" and card.get("plan_validation_status") != "invalid"]
    return DigestSection(
        section_id="research_plans",
        title="Today's Research Setups",
        kind="research_plans",
        items=email_cards[: _limit(config, "max_research_plan_cards", 5)],
        summary={
            **(summary if isinstance(summary, dict) else {}),
            "report_path": bundle.report_paths.get("Research Plans"),
            "quick_reference": email_cards[: _limit(config, "max_research_plan_quick_rows", 8)],
            "invalid_plan_count": sum(1 for card in cards if card.get("plan_status") == "invalid" or card.get("plan_validation_status") == "invalid"),
        },
        empty_message="Research plans are unavailable. Run research-plans-only from local outputs.",
    )


def build_core_watchlist_section(bundle: DigestDataBundle, config: dict[str, Any]) -> DigestSection:
    payload = bundle.raw.get("core_watchlist_json") if isinstance(bundle.raw.get("core_watchlist_json"), dict) else {}
    summary = bundle.raw.get("core_watchlist_summary_json") if isinstance(bundle.raw.get("core_watchlist_summary_json"), dict) else payload.get("summary", {})
    selected = payload.get("selected", []) if isinstance(payload, dict) else []
    selected = [row for row in selected if isinstance(row, dict)]
    selected.sort(key=lambda row: row.get("core_watchlist_score") or 0, reverse=True)
    return DigestSection(
        section_id="core_watchlist",
        title="Core 50 Watchlist",
        kind="core_watchlist",
        items=selected[: _limit(config, "max_core_watchlist_email_rows", 10)],
        summary={
            **(summary if isinstance(summary, dict) else {}),
            "report_path": bundle.report_paths.get("Core 50 Watchlist"),
            "top_liquidity_rows": sorted(selected, key=lambda row: row.get("liquidity_score") or 0, reverse=True)[:5],
            "heavy_volume_rows": sorted(selected, key=lambda row: row.get("technical_volume_score") or 0, reverse=True)[:5],
        },
        empty_message="Core 50 watchlist is unavailable. Run core-watchlist-only from local cache data.",
    )


def build_sp500_top5_section(bundle: DigestDataBundle, config: dict[str, Any]) -> DigestSection:
    payload_key = "sp500_top_picks_json" if config.get("_sp500_nightly_enabled") and isinstance(bundle.raw.get("sp500_top_picks_json"), dict) else "sp500_top5_json"
    summary_key = "sp500_top_picks_summary_json" if payload_key == "sp500_top_picks_json" and isinstance(bundle.raw.get("sp500_top_picks_summary_json"), dict) else "sp500_top5_summary_json"
    payload = bundle.raw.get(payload_key) if isinstance(bundle.raw.get(payload_key), dict) else {}
    summary = bundle.raw.get(summary_key) if isinstance(bundle.raw.get(summary_key), dict) else payload.get("summary", {})
    rows = payload.get("top5", []) if isinstance(payload, dict) else []
    rows = [row for row in rows if isinstance(row, dict)]
    rows.sort(key=lambda row: row.get("rank") or 999)
    ranked_rows = payload.get("ranked_candidates", []) if isinstance(payload, dict) and isinstance(payload.get("ranked_candidates"), list) else rows
    ranked_rows = [row for row in ranked_rows if isinstance(row, dict)]
    ranked_rows.sort(key=lambda row: row.get("rank_before_sector_balance") or row.get("rank") or 999)
    pending = payload.get("pending_candidates", []) if isinstance(payload, dict) and isinstance(payload.get("pending_candidates"), list) else []
    pending = [row for row in pending if isinstance(row, dict)]
    limit = int(config.get("_sp500_ready_count") or config.get("_sp500_top_n") or _limit(config, "max_sp500_top5_cards", 5) or 5)
    complete_count = int(summary.get("complete_setup_count", len(rows)) or 0) if isinstance(summary, dict) else len(rows)
    ready_gate = apply_ready_gate(
        ranked_rows,
        section="sp500_ready_setup",
        target_count=limit,
        minimum_current_price_rr=float(config.get("ready_to_enter", {}).get("minimum_current_price_rr", 1.5) if isinstance(config.get("ready_to_enter"), dict) else 1.5),
        max_watchlist_rows=int(config.get("ready_to_enter", {}).get("max_watchlist_names", 5) if isinstance(config.get("ready_to_enter"), dict) else 5),
    )
    strict_investment_email = _strict_investment_ready_email(config)
    display_items = ready_gate.get("actionable_items", ready_gate.get("display_items", [])) if strict_investment_email else ready_gate.get("display_items", [])
    ready_items = ready_gate.get("ready_items", [])
    display_not_ready = [] if strict_investment_email else ready_gate.get("display_not_ready_items", [])
    additional_watchlist = [] if strict_investment_email else ready_gate.get("not_ready_items", [])
    title = f"S&P 500 Top {limit} Setups"
    return DigestSection(
        section_id="sp500_top5",
        title=title,
        kind="sp500_top5",
        items=display_items,
        summary={
            **(summary if isinstance(summary, dict) else {}),
            "report_path": bundle.report_paths.get("S&P 500 Top 5") or bundle.report_paths.get("S&P 500 Top 5 HTML"),
            "top_n": limit,
            "complete_setup_count": complete_count,
            "displayed_setup_count": len(display_items),
            "ready_setup_count": len(ready_items),
            "ready_setup_target_count": limit,
            "investment_ready_required": strict_investment_email,
            "investment_ready_requested_count": limit,
            "investment_ready_count": len(display_items),
            "investment_ready_count_met": len(display_items) >= limit,
            "actionable_email_required": strict_investment_email,
            "actionable_requested_count": limit,
            "actionable_count": len(display_items),
            "actionable_count_met": len(display_items) >= limit,
            "actionable_selected_tickers": [item.get("ticker") for item in display_items],
            "displayed_setup_tickers": [item.get("ticker") for item in display_items],
            "ready_selected_tickers": [item.get("ticker") for item in ready_items],
            "waiting_setup_tickers": [item.get("ticker") for item in display_not_ready],
            "quick_reference": display_items,
            "display_not_ready_candidates": display_not_ready,
            "not_ready_candidates": additional_watchlist,
            "additional_watchlist_candidates": additional_watchlist,
            "pending_candidates": pending[: int(config.get("max_pending_watchlist_names", 5) or 5)],
            **ready_gate["summary"],
            "_ready_gate_payload": ready_gate,
        },
        empty_message="S&P 500 Top 5 is unavailable. Run --sp500 from local outputs or refresh the S&P 500 cache first.",
    )


def build_sp500_movers_section(bundle: DigestDataBundle, config: dict[str, Any]) -> DigestSection:
    payload = bundle.raw.get("sp500_movers_json") if isinstance(bundle.raw.get("sp500_movers_json"), dict) else {}
    summary = bundle.raw.get("sp500_movers_summary_json") if isinstance(bundle.raw.get("sp500_movers_summary_json"), dict) else payload.get("summary", {})
    rows = payload.get("movers", []) if isinstance(payload, dict) else []
    rows = [row for row in rows if isinstance(row, dict)]
    rows.sort(key=lambda row: row.get("rank") or 999)
    limit = int(config.get("_sp500_top_movers") or 5)
    return DigestSection(
        section_id="sp500_movers",
        title=f"S&P 500 Top {limit} Movers",
        kind="sp500_movers",
        items=rows[:limit],
        summary={
            **(summary if isinstance(summary, dict) else {}),
            "report_path": bundle.report_paths.get("S&P 500 Top Movers"),
            "top_n": limit,
        },
        empty_message="S&P 500 movers are unavailable. Run --nightly-sp500 from local outputs.",
    )


def build_emerging_leaders_section(bundle: DigestDataBundle, config: dict[str, Any]) -> DigestSection:
    payload = bundle.raw.get("emerging_leaders_json") if isinstance(bundle.raw.get("emerging_leaders_json"), dict) else {}
    summary = bundle.raw.get("emerging_leaders_summary_json") if isinstance(bundle.raw.get("emerging_leaders_summary_json"), dict) else payload.get("summary", {})
    rows = payload.get("emerging_leaders", []) if isinstance(payload, dict) else []
    rows = [row for row in rows if isinstance(row, dict)]
    rows.sort(key=lambda row: row.get("rank") or 999)
    ranked_rows = payload.get("ranked_candidates", []) if isinstance(payload, dict) and isinstance(payload.get("ranked_candidates"), list) else rows
    ranked_rows = [row for row in ranked_rows if isinstance(row, dict)]
    ranked_rows.sort(key=lambda row: row.get("rank_before_sector_balance") or row.get("rank") or 999)
    pending = payload.get("pending_candidates", []) if isinstance(payload.get("pending_candidates"), list) else []
    diagnostics = payload.get("diagnostics", []) if isinstance(payload.get("diagnostics"), list) else []
    limit = int(config.get("_emerging_ready_count") or config.get("_emerging_top_n") or summary.get("top_n_requested") or 5)
    count = int(summary.get("emerging_complete_count", len(rows)) or 0) if isinstance(summary, dict) else len(rows)
    ready_gate = apply_ready_gate(
        ranked_rows,
        section="emerging_ready_entry",
        target_count=limit,
        minimum_current_price_rr=float(config.get("ready_to_enter", {}).get("minimum_current_price_rr", 1.5) if isinstance(config.get("ready_to_enter"), dict) else 1.5),
        max_watchlist_rows=int(config.get("ready_to_enter", {}).get("max_watchlist_names", 5) if isinstance(config.get("ready_to_enter"), dict) else 5),
    )
    strict_investment_email = _strict_investment_ready_email(config)
    display_items = ready_gate.get("actionable_items", ready_gate.get("display_items", [])) if strict_investment_email else ready_gate.get("display_items", [])
    ready_items = ready_gate.get("ready_items", [])
    display_not_ready = [] if strict_investment_email else ready_gate.get("display_not_ready_items", [])
    additional_watchlist = [] if strict_investment_email else ready_gate.get("not_ready_items", [])
    title = "Emerging Leaders / Pre-Breakout Watch"
    return DigestSection(
        section_id="emerging_leaders",
        title=title,
        kind="emerging_leaders",
        items=display_items,
        summary={
            **(summary if isinstance(summary, dict) else {}),
            "top_n": limit,
            "emerging_complete_count": count,
            "emerging_displayed_count": len(display_items),
            "emerging_ready_count": len(ready_items),
            "emerging_ready_target_count": limit,
            "investment_ready_required": strict_investment_email,
            "investment_ready_requested_count": limit,
            "investment_ready_count": len(display_items),
            "investment_ready_count_met": len(display_items) >= limit,
            "actionable_email_required": strict_investment_email,
            "actionable_requested_count": limit,
            "actionable_count": len(display_items),
            "actionable_count_met": len(display_items) >= limit,
            "actionable_selected_tickers": [item.get("ticker") for item in display_items],
            "emerging_displayed_tickers": [item.get("ticker") for item in display_items],
            "emerging_ready_tickers": [item.get("ticker") for item in ready_items],
            "emerging_waiting_tickers": [item.get("ticker") for item in display_not_ready],
            "quick_reference": display_items,
            "display_not_ready_candidates": display_not_ready,
            "not_ready_candidates": additional_watchlist,
            "additional_watchlist_candidates": additional_watchlist,
            "pending_candidates": pending[: int(config.get("max_pending_watchlist_names", 5) or 5)],
            "diagnostics": diagnostics[:10],
            "report_path": bundle.report_paths.get("Emerging Leaders") or bundle.report_paths.get("Qavorel Emerging Leaders"),
            **ready_gate["summary"],
            "_ready_gate_payload": ready_gate,
        },
        empty_message="Emerging Leaders are unavailable. Run --nightly-sp500 from local outputs.",
    )


def build_broker_readiness_section(bundle: DigestDataBundle) -> DigestSection:
    payload = bundle.raw.get("broker_health_json") if isinstance(bundle.raw.get("broker_health_json"), dict) else {}
    if not payload:
        return DigestSection(
            section_id="broker_readiness",
            title="Broker Readiness",
            kind="broker_readiness",
            summary={"enabled": False, "mode": "missing"},
            empty_message="Broker readiness is unavailable.",
        )
    order_activity = payload.get("order_activity") if isinstance(payload.get("order_activity"), dict) else {}
    return DigestSection(
        section_id="broker_readiness",
        title="Broker Readiness",
        kind="broker_readiness",
        summary={
            "enabled": bool(payload.get("enabled")),
            "environment": payload.get("environment"),
            "mode": payload.get("mode"),
            "read_only_connected": bool(payload.get("read_only_connected")),
            "production_preview_enabled": bool(payload.get("production_preview_enabled") or payload.get("order_preview_enabled")),
            "sandbox_place_enabled": bool(payload.get("sandbox_place_enabled")),
            "live_place_enabled": bool(payload.get("live_place_enabled")),
            "kill_switch_enabled": bool(payload.get("kill_switch_enabled", True)),
            "new_orders_today": order_activity.get("new_orders_today", 0),
            "max_new_positions_per_day": order_activity.get("max_new_positions_per_day", 1),
            "warnings": payload.get("warnings", []),
            "errors": payload.get("errors", []),
        },
        empty_message="Broker integration is disabled.",
    )


def _sp500_section_title(requested: int, complete_count: int) -> str:
    if complete_count >= requested:
        return f"S&P 500 Top {requested} Research Setups"
    if complete_count == 1:
        return "S&P 500 Setup Brief - 1 Complete Setup"
    if complete_count == 0:
        return "S&P 500 Core Watchlist Brief - No Complete Setups Today"
    return f"S&P 500 Setup Brief - {complete_count} Complete Setups"


def _emerging_section_title(requested: int, complete_count: int) -> str:
    if complete_count >= requested:
        return f"Emerging Leaders / Pre-Breakout Watch - Top {requested}"
    if complete_count == 1:
        return "Emerging Leaders / Pre-Breakout Watch - 1 Complete Candidate"
    if complete_count == 0:
        return "Emerging Leaders / Pre-Breakout Watch - No Complete Candidates"
    return f"Emerging Leaders / Pre-Breakout Watch - {complete_count} Complete Candidates"


def _plan_status_rank(value: Any) -> int:
    return {
        "Entry Zone Active": 0,
        "Wait for Breakout": 1,
        "Wait for Pullback": 2,
        "Wait for Retest": 3,
        "Wait for Deep Pullback": 4,
        "Monitor Only": 5,
        "Risk Review Only": 6,
        "Plan Unavailable": 7,
        "Invalid Plan Geometry": 8,
    }.get(str(value or ""), 9)


def build_provider_quality_section(bundle: DigestDataBundle) -> DigestSection:
    return DigestSection(
        section_id="provider_quality",
        title="Provider Quality",
        kind="provider_quality",
        summary=bundle.provider_quality.to_dict(),
        empty_message="Provider quality summary is unavailable.",
    )


def build_freshness_provider_quality_section(bundle: DigestDataBundle) -> DigestSection:
    freshness = _freshness_summary(bundle)
    provider = bundle.provider_quality.to_dict()
    return DigestSection(
        section_id="provider_quality",
        title="Data Freshness & Provider Quality",
        kind="freshness_provider_quality",
        summary={
            **provider,
            "freshness_status": freshness.get("freshness_status", "unknown"),
            "provider_display_status": _provider_display_status(provider.get("status")),
            "raw_provider_status": provider.get("status"),
            "critical_data_status": freshness.get("critical_data_status", "unknown"),
            "optional_data_status": freshness.get("optional_data_status", "unknown"),
            "price_data_status": freshness.get("price_data_status", "unknown"),
            "fundamentals_status": freshness.get("fundamentals_status", "unknown"),
            "news_status": freshness.get("news_status", "unknown"),
            "provider_validation_status": freshness.get("provider_validation_status", provider.get("status", "unknown")),
            "fmp_mode": freshness.get("fmp_mode", "local outputs only"),
            "stale_candidate_count": freshness.get("stale_candidate_count", 0),
            "critical_stale_candidate_count": freshness.get("critical_stale_candidate_count", 0),
            "optional_unknown_candidate_count": freshness.get("optional_unknown_candidate_count", 0),
            "news_unknown_candidate_count": freshness.get("news_unknown_candidate_count", 0),
            "stale_price_count": freshness.get("stale_price_count", 0),
            "stale_fundamentals_count": freshness.get("stale_fundamentals_count", 0),
            "stale_news_count": freshness.get("stale_news_count", 0),
            "signal_blocking_stale_candidate_count": freshness.get(
                "signal_blocking_stale_candidate_count",
                freshness.get("critical_stale_candidate_count", 0),
            ),
            "partial_data_warning_count": _partial_data_warning_count(bundle),
        },
        empty_message="Data freshness and provider quality summary is unavailable.",
    )


def build_sector_watchlists_section(bundle: DigestDataBundle, config: dict[str, Any]) -> DigestSection:
    payload = bundle.raw.get("sector_watchlist_json")
    sectors = payload.get("sectors", []) if isinstance(payload, dict) else []
    if not isinstance(sectors, list):
        sectors = []
    max_sectors = _limit(config, "max_email_sectors", 8)
    max_items = _limit(config, "max_email_items_per_sector", 3)
    active = [sector for sector in sectors if isinstance(sector, dict) and sector.get("candidate_count", 0)]
    active.sort(key=lambda sector: (sector.get("catalyst_count", 0), sector.get("candidate_count", 0)), reverse=True)
    items = []
    news_status = _sector_news_status(bundle)
    for sector in active[:max_sectors]:
        sector_items = [item for item in sector.get("items", []) if isinstance(item, dict)]
        sector_items.sort(key=lambda item: (_signal_rank(str(item.get("directional_signal") or "")), -(item.get("score") or 0)))
        enriched_items = []
        for item in sector_items[:max_items]:
            enriched = dict(item)
            enriched["news_status"] = news_status
            enriched["context_summary"] = _sector_context(enriched, news_status)
            enriched_items.append(enriched)
        items.append({
            "sector_group": sector.get("sector_group"),
            "candidate_count": sector.get("candidate_count", 0),
            "strong_buy_count": sector.get("strong_buy_count", 0),
            "buy_count": sector.get("buy_count", 0),
            "watch_count": sector.get("watch_count", 0),
            "needs_review_count": sector.get("needs_review_count", 0),
            "sell_review_count": sector.get("sell_review_count", 0),
            "avoid_count": sector.get("avoid_count", 0),
            "catalyst_count": sector.get("catalyst_count", 0),
            "risk_count": sector.get("risk_count", 0),
            "stale_data_count": sector.get("stale_data_count", 0),
            "news_status": news_status,
            "top_catalyst_summary": sector.get("top_catalyst_summary"),
            "items": enriched_items,
        })
    summary = bundle.raw.get("sector_watchlist_summary_json") if isinstance(bundle.raw.get("sector_watchlist_summary_json"), dict) else {}
    return DigestSection(
        section_id="sector_watchlists",
        title="Sector & Catalyst Watchlists",
        kind="sector_watchlists",
        items=items,
        summary=summary,
        empty_message="No sector watchlist groups were available. Run signals-only to refresh local sector watchlists.",
    )


def build_links_section(bundle: DigestDataBundle) -> DigestSection:
    return DigestSection(
        section_id="full_report_links",
        title="Full Reports",
        kind="links",
        items=[{"label": label, "path": path} for label, path in bundle.report_paths.items()],
        empty_message="No report paths were available.",
    )


def _candidate_section(section_id: str, title: str, candidates: list[DigestCandidate], empty_message: str) -> DigestSection:
    return DigestSection(
        section_id=section_id,
        title=title,
        kind="candidates",
        items=[asdict(candidate) for candidate in candidates],
        summary={"total": len(candidates)},
        empty_message=empty_message,
    )


def _candidates_by_bucket(candidates: list[DigestCandidate], keyword: str) -> list[DigestCandidate]:
    return [candidate for candidate in candidates if _has_bucket(candidate, keyword)]


def _has_bucket(candidate: DigestCandidate, keyword: str) -> bool:
    text = " ".join(candidate.bucket_names).lower()
    if keyword in text:
        return True
    if keyword == "new" and (candidate.main_reason or "").lower().startswith("new entrant"):
        return True
    return False


def _status_badge(status: Any, errors: Any) -> str:
    if errors:
        return "Failed"
    text = str(status or "").lower()
    if text in {"ok", "success", "completed"}:
        return "OK"
    if text in {"partial", "scanner_failed", "failed"}:
        return "Warning"
    return "Partial"


def _severity_rank(severity: str) -> int:
    return {"critical": 4, "important": 3, "watch": 2, "info": 1}.get(str(severity).lower(), 0)


def _signal_rank(signal: str) -> int:
    order = {
        "STRONG_BUY": 0,
        "BUY": 1,
        "HOLD": 2,
        "WATCH": 3,
        "SELL_REVIEW": 4,
        "SELL": 5,
        "AVOID": 6,
        "NEEDS_REVIEW": 7,
        "DATA_BLOCKED": 8,
    }
    return order.get(signal, 99)


def _technical_label_rank(label: str) -> int:
    order = {
        "Strong Technical Confirmation": 0,
        "Positive Technical Confirmation": 1,
        "Overextended Risk": 2,
        "Mixed Technical Setup": 3,
        "Deterioration Risk": 4,
        "Weak Technical Setup": 5,
        "Insufficient Technical Data": 6,
        "Technical Indicators Unavailable": 7,
    }
    return order.get(label, 99)


def _limit(config: dict[str, Any], key: str, default: int) -> int:
    try:
        return int(config.get("limits", {}).get(key, default))
    except (TypeError, ValueError):
        return default


def _directional_summary(bundle: DigestDataBundle) -> dict[str, Any]:
    summary = bundle.raw.get("directional_signal_summary_json")
    if isinstance(summary, dict):
        return summary
    payload = bundle.raw.get("directional_signals_json")
    if isinstance(payload, dict) and isinstance(payload.get("summary"), dict):
        return payload["summary"]
    return {}


def _directional_signal_by_ticker(bundle: DigestDataBundle) -> dict[str, dict[str, Any]]:
    payload = bundle.raw.get("directional_signals_json")
    signals = payload.get("signals", []) if isinstance(payload, dict) else []
    return {str(item.get("ticker", "")).upper(): item for item in signals if isinstance(item, dict) and item.get("ticker")}


def _confidence_band(value: Any) -> str:
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return "unknown"
    if numeric >= 0.85:
        return "High"
    if numeric >= 0.65:
        return "Medium"
    if numeric >= 0.40:
        return "Low"
    return "Very Low"


def _review_reason(item: dict[str, Any], signal: dict[str, Any], candidate: DigestCandidate | None) -> str:
    buckets = item.get("bucket_names", [])
    labels = []
    text = " ".join(str(bucket) for bucket in buckets).lower()
    score = _number(signal.get("brain_v2_score") if signal else (candidate.brain_v2_score if candidate else None))
    risks = [str(value) for value in (signal.get("risk_flags", []) if signal else (candidate.risk_flags if candidate else []))]
    if "new" in text:
        labels.append("new Top 25 entrant")
    if "breakout" in text:
        labels.append("breakout setup")
    if "volume" in text:
        labels.append("volume confirmation")
    if "rising" in text:
        labels.append("rising score")
    if "dropped" in text:
        labels.append("prior status changed")
    if "high_risk" in text:
        labels.append("risk review")
    signal_label = str(signal.get("signal") or "") if signal else ""
    if signal_label == "SELL_REVIEW":
        labels.append("deterioration review signal")
    elif signal_label == "BUY":
        labels.append("positive signal confirmed")
    if score is not None and score >= 75:
        labels.append(f"strong base score {score:.1f}")
    elif score is not None and score >= 65:
        labels.append(f"moderate score {score:.1f}")
    reason = ", ".join(labels) if labels else str(item.get("reason") or "review queue priority")
    if any("negative_free_cash_flow" in risk for risk in risks):
        return f"{reason}, but negative free cash flow requires review."
    if any("high_debt" in risk for risk in risks):
        return f"{reason}, with debt risk requiring review."
    if any("partial_data" in risk for risk in risks):
        return f"{reason}, with partial data warning."
    return reason + "."


def _candidate_positive_drivers(candidate: DigestCandidate | None) -> list[str]:
    if not candidate:
        return []
    drivers = []
    if candidate.brain_v2_score is not None:
        drivers.append("Brain v2 Top 25")
    if _has_bucket(candidate, "breakout"):
        drivers.append("breakout watch")
    if _has_bucket(candidate, "new"):
        drivers.append("new entrant")
    if _has_bucket(candidate, "rising"):
        drivers.append("rising candidate")
    return drivers


def _data_quality_note(signal: dict[str, Any], candidate: DigestCandidate | None) -> str:
    if signal and signal.get("data_quality") is not None:
        return f"data quality {signal.get('data_quality')}"
    if candidate and candidate.data_quality is not None:
        return f"data quality {candidate.data_quality}"
    if signal and signal.get("missing_data"):
        return "missing data noted"
    return "no data-quality note"


def _freshness_summary(bundle: DigestDataBundle) -> dict[str, Any]:
    summary = bundle.raw.get("freshness_summary_json")
    if isinstance(summary, dict):
        return summary
    payload = bundle.raw.get("freshness_json")
    if isinstance(payload, dict) and isinstance(payload.get("summary"), dict):
        return payload["summary"]
    return {}


def _partial_data_warning_count(bundle: DigestDataBundle) -> int:
    tickers: set[str] = set()
    for candidate in bundle.candidates:
        if any("partial_data" in str(flag) for flag in candidate.risk_flags + candidate.missing_data):
            tickers.add(candidate.ticker)
    payload = bundle.raw.get("directional_signals_json") if isinstance(bundle.raw.get("directional_signals_json"), dict) else {}
    for item in payload.get("signals", []) if isinstance(payload.get("signals"), list) else []:
        if not isinstance(item, dict):
            continue
        values = []
        for key in ["risk_flags", "negative_drivers", "missing_data"]:
            values.extend(str(value) for value in _list(item.get(key)))
        if any("partial_data" in value for value in values) and item.get("ticker"):
            tickers.add(str(item["ticker"]).upper())
    return len(tickers)


def _alert_breakdown(bundle: DigestDataBundle) -> dict[str, int]:
    summary = bundle.raw.get("alert_summary_json") if isinstance(bundle.raw.get("alert_summary_json"), dict) else {}
    if not summary:
        alerts_payload = bundle.raw.get("alerts_json") if isinstance(bundle.raw.get("alerts_json"), dict) else {}
        summary = alerts_payload.get("summary", {}) if isinstance(alerts_payload.get("summary"), dict) else {}
    total = _int(summary.get("total_alerts")) or bundle.status.alert_count or 0
    critical = _int(summary.get("critical_count")) or bundle.status.critical_alert_count or 0
    important = _int(summary.get("important_count")) or bundle.status.important_alert_count or 0
    watch = _int(summary.get("watch_count")) or 0
    info = _int(summary.get("info_count")) or 0
    suppressed = _int(summary.get("suppressed_alerts")) or 0
    watch_info = watch + info
    if watch_info == 0:
        watch_info = max(0, total - critical - important)
    return {
        "total": total,
        "critical": critical,
        "important": important,
        "watch": watch,
        "info": info,
        "suppressed": suppressed,
        "watch_info": watch_info,
    }


def _news_status_message(summary: dict[str, Any], has_catalysts: bool) -> str:
    if has_catalysts:
        return "Recent catalyst records are available in local outputs."
    if not summary:
        return "News freshness is unknown in local outputs. No high-confidence catalysts are available."
    if summary.get("generated_at") or summary.get("tickers_requested") is not None or summary.get("total_news_items") is not None:
        return "News scan completed. No high-confidence catalysts detected."
    return "News freshness is unknown in local outputs. No high-confidence catalysts are available."


def _number(value: Any) -> float | None:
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


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _calibration_summary(bundle: DigestDataBundle) -> dict[str, Any]:
    summary = bundle.raw.get("signal_calibration_summary_json")
    if isinstance(summary, dict):
        return summary
    signal_summary = _directional_summary(bundle)
    if isinstance(signal_summary.get("calibration_v2"), dict):
        return signal_summary["calibration_v2"]
    return {}


def _confirmed_history(candidate: DigestCandidate) -> bool:
    return any("confirmed" in str(bucket).lower() for bucket in candidate.bucket_names) and not (candidate.main_reason or "").lower().startswith("new entrant")


def _provider_display_status(status: Any) -> str:
    text = str(status or "unknown").strip().lower()
    if text in {"passed", "ok", "healthy", "available", "success"}:
        return "Healthy"
    if text in {"passed_with_warnings", "warning", "partial"}:
        return "Warning"
    if text in {"degraded", "fallback", "partial_success"}:
        return "Degraded"
    if text in {"failed", "missing", "error"}:
        return "Failed"
    return "Unknown"


def _enrich_signal_digest_fields(item: dict[str, Any]) -> dict[str, Any]:
    output = dict(item)
    output["confidence_percent"] = _percent_value(output.get("confidence"))
    output["data_quality_percent"] = _percent_value(output.get("data_quality"))
    output["signal_reliability_percent"] = _percent_value(output.get("data_reliability_score"))
    if not isinstance(output.get("confidence_explanation"), dict):
        output["confidence_explanation"] = {
            "confidence_band": _confidence_band(output.get("confidence")),
            "confidence_percent": output.get("confidence_percent"),
            "summary": _confidence_reason_from_signal(output),
        }
    return output


def _compact_directional_groups(signals: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    group_specs = {
        "STRONG_BUY": 3,
        "BUY": 4,
        "SELL_REVIEW": 3,
        "SELL": 3,
        "WATCH": 4,
    }
    groups: dict[str, list[dict[str, Any]]] = {}
    for signal, group_limit in group_specs.items():
        rows = [item for item in signals if item.get("signal") == signal]
        rows.sort(key=lambda item: (item.get("rank") or 999, -(item.get("brain_v2_score") or 0)))
        groups[signal] = [_compact_signal_item(item) for item in rows[:group_limit]]
    return groups


def _compact_signal_item(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "ticker": item.get("ticker"),
        "company_name": item.get("company_name"),
        "signal": item.get("signal"),
        "score": item.get("brain_v2_score"),
        "confidence_percent": item.get("confidence_percent"),
        "confidence_band": (item.get("confidence_explanation") or {}).get("confidence_band") if isinstance(item.get("confidence_explanation"), dict) else _confidence_band(item.get("confidence")),
        "context": _signal_brief_context(item),
        "confidence_explanation": item.get("confidence_explanation"),
        "signal_grade": item.get("signal_grade"),
        "signal_subtype": item.get("signal_subtype"),
    }


def _signal_brief_context(item: dict[str, Any]) -> str:
    subtype = str(item.get("signal_subtype") or "")
    risks = [str(value) for value in (item.get("blocking_issues") or item.get("negative_drivers") or item.get("risk_flags") or [])]
    if item.get("signal") == "SELL_REVIEW":
        return "deterioration review"
    if any("partial_data" in risk for risk in risks):
        return "partial data warning"
    if any("negative_free_cash_flow" in risk for risk in risks):
        return "negative FCF risk"
    if any("high_debt" in risk for risk in risks):
        return "debt risk"
    if subtype == "calibrated_buy":
        return "positive signal confirmed"
    if subtype == "near_buy":
        return "near positive threshold"
    if subtype:
        return subtype.replace("_", " ")
    return str(item.get("signal_reason") or "current signal context")


def _confidence_explanation(signal: dict[str, Any], candidate: DigestCandidate | None) -> dict[str, Any]:
    if isinstance(signal.get("confidence_explanation"), dict):
        explanation = dict(signal["confidence_explanation"])
        explanation.setdefault("confidence_percent", _percent_value(signal.get("confidence")))
        explanation.setdefault("confidence_band", _confidence_band(signal.get("confidence")))
        return explanation
    confidence = signal.get("confidence") if signal else (candidate.confidence if candidate else None)
    data_quality = signal.get("data_quality") if signal else (candidate.data_quality if candidate else None)
    return {
        "confidence_band": _confidence_band(confidence),
        "confidence_percent": _percent_value(confidence),
        "summary": _confidence_reason_from_signal(signal) if signal else (candidate.confidence_explanation if candidate else "confidence context unavailable"),
        "data_quality_percent": _percent_value(data_quality),
        "signal_reliability_percent": _percent_value(signal.get("data_reliability_score") if signal else (candidate.signal_reliability_percent if candidate else None)),
    }


def _confidence_reason_from_signal(signal: dict[str, Any]) -> str:
    reasons: list[str] = []
    negative = [str(value) for value in signal.get("negative_drivers", [])]
    missing = [str(value) for value in signal.get("missing_data", [])]
    if any("partial_data" in value for value in negative + missing):
        reasons.append("partial data warning")
    if any("outcome" in value for value in negative):
        reasons.append("no completed outcome window")
    if signal.get("data_reliability_score") is not None:
        reasons.append("provider data fresh" if (_number(signal.get("data_reliability_score")) or 0) >= 75 else "provider reliability mixed")
    if signal.get("positive_evidence_score") is not None:
        reasons.append(f"evidence score {(_number(signal.get('positive_evidence_score')) or 0):.0f}")
    return ", ".join(reasons) if reasons else "local scanner evidence available"


def _percent_value(value: Any) -> float | None:
    numeric = _number(value)
    if numeric is None:
        return None
    return round(numeric * 100, 1) if numeric <= 1 else round(numeric, 1)


def _risk_specific_reason(candidate: DigestCandidate, signal: dict[str, Any]) -> str:
    risks = [str(value) for value in (signal.get("risk_flags") or candidate.risk_flags)]
    score = _number(signal.get("brain_v2_score") or candidate.brain_v2_score or candidate.score)
    prefix = ""
    if score is not None and score >= 75:
        prefix = " despite strong score"
    if any("negative_free_cash_flow" in risk for risk in risks) and any("partial_data" in risk for risk in risks):
        return f"Negative free cash flow and partial data warning limit confidence{prefix}."
    if any("negative_free_cash_flow" in risk for risk in risks):
        return f"Negative free cash flow requires review{prefix}."
    if any("high_debt" in risk for risk in risks) and any("partial_data" in risk for risk in risks):
        return f"High debt-to-equity and partial data warning require review{prefix}."
    if any("high_debt" in risk for risk in risks):
        return f"High debt-to-equity requires review{prefix}."
    if any("partial_data" in risk for risk in risks):
        return f"Partial data warning limits confidence{prefix}."
    if candidate.confidence is not None and candidate.confidence < 0.65:
        return "Low confidence requires review before relying on this candidate."
    return candidate.main_risk or "Risk flags require review before relying on this candidate."


def _has_risk_section_flag(risk_flags: list[str]) -> bool:
    risk_text = " ".join(str(flag) for flag in risk_flags)
    return any(
        marker in risk_text
        for marker in [
            "negative_free_cash_flow",
            "high_debt_to_equity",
            "legal_regulatory",
            "financing_dilution",
            "provider_conflict",
            "partial_data_fetch_warning",
        ]
    )


def _sector_news_status(bundle: DigestDataBundle) -> str:
    summary = bundle.raw.get("news_summary_json") if isinstance(bundle.raw.get("news_summary_json"), dict) else {}
    freshness = _freshness_summary(bundle)
    if summary.get("generated_at") or summary.get("tickers_requested") is not None or summary.get("total_news_items") is not None:
        return "news scan completed"
    if freshness.get("news_status") == "unknown" or freshness.get("news_unknown_candidate_count"):
        return "news unknown"
    return "no high-confidence catalyst"


def _sector_context(item: dict[str, Any], news_status: str) -> str:
    parts = [str(item.get("directional_signal") or "WATCH")]
    positive = _sector_positive_context(item)
    risk = _sector_risk_context(item)
    catalyst = _sector_catalyst_context(item, news_status)
    freshness = _sector_freshness_context(item)
    for value in [positive, risk, catalyst, freshness]:
        if value and value not in parts:
            parts.append(value)
    return " · ".join(parts)


def _sector_positive_context(item: dict[str, Any]) -> str:
    reason = str(item.get("reason") or "").lower()
    sector = str(item.get("sector_group") or "")
    if item.get("directional_signal") == "SELL_REVIEW":
        return "deterioration review"
    if item.get("directional_signal") == "BUY":
        return "breakout/volume confirmation"
    if "defense" in sector.lower():
        return "defense/aerospace watchlist"
    if "datacenter" in sector.lower() or "ai" in sector.lower():
        return "AI/datacenter group"
    if item.get("score") is not None and (_number(item.get("score")) or 0) >= 75:
        return "strong score"
    if "alert" in reason:
        return "alert context"
    return ""


def _sector_risk_context(item: dict[str, Any]) -> str:
    risks = [str(value) for value in item.get("risk_flags", [])]
    if any("negative_free_cash_flow" in risk for risk in risks):
        return "negative FCF risk"
    if any("high_debt" in risk for risk in risks):
        return "debt risk"
    if any("partial_data" in risk for risk in risks):
        return "partial data warning"
    return ""


def _sector_catalyst_context(item: dict[str, Any], news_status: str) -> str:
    if item.get("catalyst_count"):
        return f"{item.get('catalyst_count')} catalyst"
    if news_status == "news unknown":
        return "news unknown"
    return "no high-confidence catalyst"


def _sector_freshness_context(item: dict[str, Any]) -> str:
    stale_flags = [str(value) for value in item.get("stale_flags", [])]
    if any("critical" in flag or "price" in flag for flag in stale_flags):
        return "critical freshness warning"
    if stale_flags:
        return "freshness warning"
    return ""
