import json
from pathlib import Path


def make_digest_config(tempdir: str) -> dict:
    temp = Path(tempdir)
    nightly = temp / "nightly"
    digest = temp / "digests"
    nightly.mkdir(parents=True, exist_ok=True)
    candidate = {
        "ticker": "TEST",
        "company_name": "Test Systems Inc.",
        "score": 82.0,
        "confidence": 0.88,
        "risk_flags": ["missing_fundamentals"],
        "missing_data": ["fundamentals"],
        "brain_v2": {
            "brain_v2_score": 84.0,
            "current_rank": 1,
            "confidence": 0.88,
            "new_entrant": True,
            "score_gainer": True,
            "score_change": 8.0,
            "explanation": {"score_change_summary": "New entrant into the Top 25 versus prior state."},
            "flags": {
                "breakout": {"fresh_breakout_candidate": True},
                "volume": {"relative_volume_high": True},
                "earnings": {"upcoming_earnings_within_14d": False},
            },
        },
        "score_breakdown": {"provider_quality_band": "high"},
    }
    _write_json(nightly / "latest_report.json", {"tickers_scanned": 10, "passed_filters": 3, "top_25": [candidate]})
    (nightly / "latest_report.md").write_text("# AlphaHunter Report\n", encoding="utf-8")
    _write_json(nightly / "run_log.json", {"status": "ok"})
    _write_json(nightly / "brain_v2_top_25.json", [candidate])
    _write_json(nightly / "top_25.json", [candidate])
    _write_json(nightly / "candidate_diagnostics.json", [{"ticker": "TEST", "data_quality": 0.9}])
    _write_json(nightly / "alerts.json", {"alerts": [{"ticker": "TEST", "alert_type": "score_surge", "severity": "important", "priority_score": 88, "title": "Score surge", "reason": "Score increased materially."}], "summary": {"total_alerts": 30, "unsuppressed_alerts": 1, "important_count": 1, "critical_count": 0, "watch_count": 4, "info_count": 25}})
    _write_json(nightly / "alert_summary.json", {"total_alerts": 30, "unsuppressed_alerts": 1, "important_count": 1, "critical_count": 0, "watch_count": 4, "info_count": 25})
    _write_json(nightly / "news_summary.json", {"catalyst_count": 1, "positive_catalyst_count": 1, "risk_catalyst_count": 0, "manual_review_count": 0})
    _write_json(nightly / "catalysts.json", {"catalysts": [{"ticker": "TEST", "category": "customer_win_contract", "sentiment_label": "positive", "title": "Test awarded contract", "publisher": "Example Wire", "age_days": 1.0, "relevance_score": 0.8, "materiality_score": 0.7, "catalyst_score_impact": 4.0, "risk_score_impact": 0.0}]})
    _write_json(nightly / "directional_signals.json", {"enabled": True, "signals": [{"ticker": "TEST", "signal": "BUY", "signal_strength": "medium", "signal_reason": "Strong evidence-backed setup.", "brain_v2_score": 84.0, "confidence": 0.88, "manual_checks_required": ["inspect risk flags"], "negative_drivers": ["missing fundamentals"], "blocking_issues": [], "calibration_v2_enabled": True, "signal_grade": "B", "signal_subtype": "calibrated_buy", "confidence_explanation": {"confidence_band": "High", "confidence_percent": 88, "summary": "provider data fresh"}}], "summary": {"enabled": True, "candidate_count": 1, "signal_counts": {"BUY": 1}}})
    _write_json(nightly / "directional_signal_summary.json", {"enabled": True, "candidate_count": 1, "signal_counts": {"BUY": 1}})
    _write_json(nightly / "signal_calibration_summary.json", {"enabled": True, "candidate_count": 1, "signal_changed_count": 1, "signal_counts": {"WATCH": 1}, "distribution": {"warning_flags": []}, "provider_calls_made": 0})
    _write_json(nightly / "directional_signal_input_diagnostics.json", [{"ticker": "TEST", "final_signal": "BUY", "candidate_record_complete": True}])
    _write_json(nightly / "triage_summary.json", {"review_queue_count": 1})
    _write_json(nightly / "review_queue.json", [{"ticker": "TEST", "company_name": "Test Systems Inc.", "priority_score": 91, "reason": "Review first candidate.", "bucket_names": ["new_entrants", "rising_candidates"], "risk_flags": ["missing_fundamentals"]}])
    _write_json(nightly / "backtest_summary.json", {"strategy_count": 2, "completed_candidate_windows": 3, "pending_candidate_windows": 5, "best_strategy_5d": "top_10_brain_v2", "best_strategy_21d": None, "sample_size_warnings": ["low_sample_size"]})
    _write_json(nightly / "provider_summary.json", {"primary_provider": "fmp", "providers_available": ["fmp", "yfinance"], "provider_conflict_count": 0, "fallback_counts": {"yfinance": 1}})
    _write_json(nightly / "provider_validation.json", {"validation_status": "passed"})
    _write_json(nightly / "technical_summary.json", {"enabled": True, "mode": "shadow", "ta_available": True, "provider_calls_made": 0, "local_only_mode": True, "strong_technical_confirmation_count": 1, "positive_technical_confirmation_count": 0, "mixed_technical_setup_count": 0, "weak_technical_setup_count": 0, "overextended_risk_count": 0, "insufficient_history_count": 0})
    _write_json(nightly / "technical_signals.json", {"signals": [], "composites": [{"ticker": "TEST", "company_name": "Test Systems Inc.", "technical_confirmation_label": "Strong Technical Confirmation", "technical_composite_score": 84, "trend_score": 90, "momentum_score": 80, "volume_confirmation_score": 85, "volatility_risk_score": 25, "technical_signal_summary": "Strong Technical Confirmation: price_above_sma_50, macd_positive."}]})
    _write_json(nightly / "technical_indicators.json", {"indicators": [{"ticker": "TEST", "indicator_name": "rsi", "latest_value": 61}]})
    (nightly / "latest_technical_report.md").write_text("# Technical Report\n", encoding="utf-8")
    _write_json(nightly / "technical_performance_summary.json", {"enabled": True, "mode": "local_outputs_only", "provider_calls_made": 0, "fmp_calls_made": 0, "local_only_mode": True, "events_total": 1, "events_added_this_run": 1, "completed_windows": 0, "pending_windows": 4, "unavailable_windows": 0, "limited_sample_warnings": [], "calibration_suggestion_count": 1})
    _write_json(nightly / "technical_performance.json", {"summary": {"events_total": 1}, "cohorts": [{"cohort_type": "technical_label", "cohort_name": "Strong Technical Confirmation", "window_name": "one_day", "completed_count": 0, "pending_count": 1, "limited_sample_warning": True}], "indicator_effectiveness": [{"indicator_flag": "macd_positive", "window_name": "one_day", "metrics": {"completed_count": 0, "average_return": None, "hit_rate": None}}], "calibration_suggestions": [{"suggestion_id": "limited_sample_wait", "suggestion": "Continue collecting outcome windows.", "sample_size": 0, "apply_automatically": False}]})
    (nightly / "latest_technical_performance.md").write_text("# Technical Performance Report\n", encoding="utf-8")
    (nightly / "technical_calibration_suggestions.md").write_text("# Technical Calibration Suggestions\n", encoding="utf-8")
    research_plan = {
        "ticker": "TEST",
        "company_name": "Test Systems Inc.",
        "plan_status": "generated",
        "signal": "BUY",
        "signal_display": "Buy",
        "setup_type": "Breakout Watch",
        "current_price": 68.2,
        "price_date": "2026-06-01",
        "price_freshness": "fresh",
        "ideal_entry_low": 66.8,
        "ideal_entry_high": 68.1,
        "ideal_entry_mid": 67.45,
        "trigger_price": 68.4,
        "target_1": 72.4,
        "target_2": 76.8,
        "stretch_target": 81.2,
        "invalidation_level": 63.9,
        "reward_risk_target_2": 2.1,
        "plan_geometry_status": "valid",
        "plan_actionability_label": "Wait for Breakout",
        "atr_check_label": "Realistic",
        "atr_check_score": 84,
        "volume_confirmation_label": "Positive",
        "volume_confirmation_score": 82,
        "relative_strength_label": "Outperforming",
        "relative_strength_score": 80,
        "entry_zone_rr_label": "Attractive",
        "current_price_rr_label": "Acceptable",
        "time_horizon": "5-21 trading days",
        "thesis_bullets": ["Positive directional signal confirmed.", "Technical trend is constructive."],
        "caution_bullets": ["Confirm latest price before using levels."],
        "technical_readout_bullets": ["Price is above key moving averages."],
        "main_risk_bullets": ["Partial data warning limits confidence."],
        "research_invalidation_bullets": ["Price breaks below invalidation level."],
        "next_check_bullets": ["Confirm latest price freshness."],
        "provider_calls_made": 0,
        "fmp_calls_made": 0,
        "local_only_mode": True,
    }
    _write_json(
        nightly / "research_plans.json",
        {"cards": [research_plan], "summary": {"plans_generated": 1, "provider_calls_made": 0, "fmp_calls_made": 0}},
    )
    _write_json(nightly / "research_plan_summary.json", {"plans_generated": 1, "provider_calls_made": 0, "fmp_calls_made": 0})
    (nightly / "latest_research_plans.md").write_text("# Research Plans\n", encoding="utf-8")
    (nightly / "latest_research_plans.html").write_text("<html><body><h1>Research Plans</h1></body></html>\n", encoding="utf-8")
    (nightly / "research_plan_validation.html").write_text("<html><body><h1>Research Plan Validation</h1></body></html>\n", encoding="utf-8")
    (nightly / "research_plan_quality.html").write_text("<html><body><h1>Research Plan Quality</h1></body></html>\n", encoding="utf-8")
    (nightly / "research_setup_quality.html").write_text("<html><body><h1>Research Setup Quality</h1></body></html>\n", encoding="utf-8")
    core_record = {
        "ticker": "TEST",
        "company_name": "Test Systems Inc.",
        "sector": "Information Technology",
        "core_watchlist_score": 88.0,
        "liquidity_score": 91.0,
        "track_record_score": 80.0,
        "quality_score": 85.0,
        "technical_volume_score": 70.0,
        "turnover_status": "added",
        "selected": True,
    }
    _write_json(
        nightly / "core_watchlist.json",
        {"selected": [core_record], "summary": {"selected_count": 1, "sector_coverage_count": 1, "provider_calls_made": 0, "fmp_calls_made": 0, "top_liquidity": ["TEST"], "additions": ["TEST"], "review_for_removal": []}},
    )
    _write_json(nightly / "core_watchlist_summary.json", {"selected_count": 1, "sector_coverage_count": 1, "provider_calls_made": 0, "fmp_calls_made": 0, "top_liquidity": ["TEST"], "additions": ["TEST"], "review_for_removal": []})
    (nightly / "latest_core_watchlist.md").write_text("# Core 50 Watchlist\n", encoding="utf-8")
    (nightly / "latest_core_watchlist.html").write_text("<html><body><h1>Core 50 Watchlist</h1></body></html>\n", encoding="utf-8")
    config = {
        "digest_name": "test_digest",
        "enabled": True,
        "timezone": "America/New_York",
        "input_files": {
            "latest_report_json": str(nightly / "latest_report.json"),
            "latest_report_md": str(nightly / "latest_report.md"),
            "run_log_json": str(nightly / "run_log.json"),
            "top_25_json": str(nightly / "top_25.json"),
            "brain_v2_top_25_json": str(nightly / "brain_v2_top_25.json"),
            "candidate_diagnostics_json": str(nightly / "candidate_diagnostics.json"),
            "alerts_json": str(nightly / "alerts.json"),
            "alert_summary_json": str(nightly / "alert_summary.json"),
            "news_summary_json": str(nightly / "news_summary.json"),
            "catalysts_json": str(nightly / "catalysts.json"),
            "news_report_md": str(nightly / "latest_news_report.md"),
            "directional_signals_json": str(nightly / "directional_signals.json"),
            "directional_signal_summary_json": str(nightly / "directional_signal_summary.json"),
            "directional_signal_report_md": str(nightly / "latest_directional_signals.md"),
            "directional_signal_diagnostics_json": str(nightly / "directional_signal_input_diagnostics.json"),
            "directional_signal_diagnostics_md": str(nightly / "directional_signal_input_diagnostics.md"),
            "signal_calibration_summary_json": str(nightly / "signal_calibration_summary.json"),
            "signal_calibration_report_md": str(nightly / "latest_signal_calibration_report.md"),
            "triage_summary_json": str(nightly / "triage_summary.json"),
            "review_queue_json": str(nightly / "review_queue.json"),
            "backtest_summary_json": str(nightly / "backtest_summary.json"),
            "provider_summary_json": str(nightly / "provider_summary.json"),
            "provider_validation_json": str(nightly / "provider_validation.json"),
            "technical_indicators_json": str(nightly / "technical_indicators.json"),
            "technical_signals_json": str(nightly / "technical_signals.json"),
            "technical_summary_json": str(nightly / "technical_summary.json"),
            "technical_report_md": str(nightly / "latest_technical_report.md"),
            "technical_performance_summary_json": str(nightly / "technical_performance_summary.json"),
            "technical_performance_json": str(nightly / "technical_performance.json"),
            "technical_performance_md": str(nightly / "latest_technical_performance.md"),
            "technical_calibration_suggestions_md": str(nightly / "technical_calibration_suggestions.md"),
            "research_plans_json": str(nightly / "research_plans.json"),
            "research_plan_summary_json": str(nightly / "research_plan_summary.json"),
            "research_plans_md": str(nightly / "latest_research_plans.md"),
            "research_plans_html": str(nightly / "latest_research_plans.html"),
            "research_plan_validation_html": str(nightly / "research_plan_validation.html"),
            "research_plan_quality_html": str(nightly / "research_plan_quality.html"),
            "research_setup_quality_html": str(nightly / "research_setup_quality.html"),
            "core_watchlist_json": str(nightly / "core_watchlist.json"),
            "core_watchlist_summary_json": str(nightly / "core_watchlist_summary.json"),
            "core_watchlist_md": str(nightly / "latest_core_watchlist.md"),
            "core_watchlist_html": str(nightly / "latest_core_watchlist.html"),
            "backtest_report_md": str(nightly / "latest_lightweight_backtest.md"),
        },
        "output": {
            "digest_dir": str(digest),
            "latest_digest_html": str(digest / "latest_email_digest.html"),
            "latest_digest_text": str(digest / "latest_email_digest.txt"),
            "latest_digest_json": str(digest / "latest_email_digest.json"),
            "latest_interactive_report": str(digest / "latest_interactive_report.html"),
            "preview_html": str(digest / "previews" / "latest_preview.html"),
        },
        "branding": {
            "brand": "AlphaHunter",
            "report_title": "Market Intelligence Brief",
            "title": "AlphaHunter",
            "subtitle": "Pre-Market Research • Directional Signals • Sector Watchlists • Risk Intelligence",
        },
        "sections": {
            "status": True,
            "smart_alerts": True,
            "news_catalysts": True,
            "directional_signals": False,
            "review_queue": True,
            "new_entrants": True,
            "rising_candidates": True,
            "confirmed_watchlist": True,
            "high_risk": True,
            "weak_outcomes": True,
            "upcoming_earnings": True,
            "backtest_snapshot": True,
            "provider_quality": True,
            "technical_confirmation": True,
            "technical_performance": True,
            "research_plans": True,
            "core_watchlist": True,
            "full_report_links": True,
        },
        "limits": {"max_alerts": 7, "max_news_catalysts": 8, "max_directional_signals": 12, "max_review_queue_items": 8, "max_new_entrants": 5, "max_rising_candidates": 5, "max_confirmed_watchlist": 5, "max_high_risk": 5, "max_weak_outcomes": 5, "max_upcoming_earnings": 5, "max_research_plan_cards": 5, "max_research_plan_quick_rows": 8, "max_core_watchlist_email_rows": 10},
        "style": {"max_width_px": 760},
        "email": {"html_enabled": True, "plain_text_fallback": True},
        "safety": {"require_disclaimer": True, "block_recommendation_language": True},
    }
    config_path = temp / "email_digest_config.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    return {"config": config, "config_path": config_path, "nightly": nightly, "digest": digest}


def _write_json(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload), encoding="utf-8")
