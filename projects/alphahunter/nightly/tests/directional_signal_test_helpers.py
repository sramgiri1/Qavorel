from __future__ import annotations

import json
from pathlib import Path


def make_signal_candidate(
    ticker: str = "TEST",
    *,
    score: float = 82.0,
    confidence: float = 0.78,
    data_quality: float = 0.80,
    score_change: float = 5.0,
    buckets: list[str] | None = None,
    risk_flags: list[str] | None = None,
    missing_data: list[str] | None = None,
    catalysts: list[dict] | None = None,
    outcome: dict | None = None,
    previous_score: float | None = None,
    times_in_top_25: int = 0,
    earnings_days: int | None = None,
    price_above_200dma: bool | None = True,
    price_above_50dma: bool | None = True,
):
    from projects.alphahunter.nightly.directional_signals.signal_types import DirectionalSignalCandidate

    earnings = {}
    if earnings_days is not None:
        earnings["days_until_earnings"] = earnings_days
    return DirectionalSignalCandidate(
        ticker=ticker,
        company_name=f"{ticker} Systems",
        rank=1,
        previous_rank=4,
        brain_v2_score=score,
        previous_brain_v2_score=previous_score,
        brain_score_change=score_change,
        base_score=score - 5,
        confidence=confidence,
        data_quality=data_quality,
        quality_status="ok",
        risk_flags=risk_flags or [],
        missing_data=missing_data or [],
        bucket_names=buckets or ["rising_candidates", "breakout_watch"],
        alert_context={"alerts": [], "review_queue_priority": 85},
        outcome_context=outcome or {},
        provider_quality_context={"signals": {"price_above_50dma": price_above_50dma, "price_above_200dma": price_above_200dma}, "provider_conflicts": []},
        news_catalyst_context={"catalysts": catalysts or []},
        earnings_context=earnings,
        times_in_top_25=times_in_top_25,
        source_paths={"fixture": "test"},
    )


def positive_catalyst():
    return {
        "ticker": "TEST",
        "category": "customer_win_contract",
        "sentiment_label": "positive",
        "catalyst_score_impact": 5.0,
        "risk_score_impact": 0.0,
    }


def negative_catalyst(category: str = "guidance_negative"):
    return {
        "ticker": "TEST",
        "category": category,
        "sentiment_label": "negative",
        "catalyst_score_impact": 0.0,
        "risk_score_impact": -6.0,
    }


def write_signal_fixture(temp: Path) -> Path:
    brain = temp / "brain.json"
    diagnostics = temp / "diagnostics.json"
    triage = temp / "triage.json"
    review = temp / "review.json"
    alerts = temp / "alerts.json"
    outcomes = temp / "outcomes.json"
    provider_validation = temp / "provider_validation.json"
    backtest = temp / "backtest.json"
    catalysts = temp / "catalysts.json"
    news_summary = temp / "news_summary.json"
    latest_report = temp / "latest_report.json"
    latest_report_md = temp / "latest_report.md"
    candidate = {
        "ticker": "TEST",
        "company_name": "Test Systems",
        "score": 83.0,
        "confidence": 0.84,
        "risk_flags": [],
        "missing_data": [],
        "signals": {"provider_quality_score": 0.88, "price_above_50dma": True, "price_above_200dma": True, "provider_conflicts": []},
        "brain_v2": {
            "brain_v2_rank": 1,
            "brain_v2_score": 90.0,
            "brain_score_change": 10.0,
            "previous_brain_v2_score": 80.0,
            "new_entrant": True,
            "score_gainer": True,
            "flags": {
                "breakout": {"strong_breakout_candidate": True},
                "volume": {"relative_volume_high": True},
                "earnings": {"days_until_earnings": 20},
            },
        },
    }
    _write_json(brain, [candidate])
    _write_json(diagnostics, [{"ticker": "TEST", "data_quality": 0.88, "quality_status": "ok"}])
    _write_json(triage, {"buckets": {"confirmed_watchlist": [{"ticker": "TEST"}], "breakout_watch": [{"ticker": "TEST"}]}})
    _write_json(review, [{"ticker": "TEST", "company_name": "Test Systems", "priority_score": 90, "bucket_names": ["confirmed_watchlist"]}])
    _write_json(alerts, {"alerts": [{"ticker": "TEST", "alert_type": "score_surge", "severity": "important", "priority_score": 88}]})
    _write_json(outcomes, [{"selection": {"ticker": "TEST"}, "outcome": {"ticker": "TEST", "current_return": 0.08, "max_drawdown": -0.02}}])
    _write_json(provider_validation, {"validation_status": "passed", "provider_conflict_count": 0})
    _write_json(backtest, {"strategy_count": 3, "best_strategy_5d": "top_10_brain_v2"})
    _write_json(catalysts, {"catalysts": [positive_catalyst()]})
    _write_json(news_summary, {"catalyst_count": 1})
    _write_json(latest_report, {"top_25": [candidate], "generated_at": "2026-05-31T12:00:00Z"})
    latest_report_md.write_text("# AlphaHunter Report\n\n## Disclaimer\n\nRequired disclaimer.\n", encoding="utf-8")
    config = {
        "signal_system_name": "test_signals",
        "enabled": True,
        "explicit_opt_in_required": True,
        "environment_flag": "ALPHAHUNTER_DIRECTIONAL_SIGNALS",
        "input_files": {
            "latest_report_json": str(latest_report),
            "brain_v2_top_25_json": str(brain),
            "candidate_diagnostics_json": str(diagnostics),
            "triage_report_json": str(triage),
            "review_queue_json": str(review),
            "alerts_json": str(alerts),
            "candidate_outcomes_json": str(outcomes),
            "provider_validation_json": str(provider_validation),
            "backtest_summary_json": str(backtest),
            "news_catalysts_json": str(catalysts),
            "news_summary_json": str(news_summary),
        },
        "output": {
            "signals_json": str(temp / "latest_directional_signals.json"),
            "signals_md": str(temp / "latest_directional_signals.md"),
            "signal_summary_json": str(temp / "latest_directional_signal_summary.json"),
        },
        "thresholds": {
            "strong_buy_score": 88,
            "buy_score": 78,
            "watch_score": 65,
            "hold_score": 70,
            "sell_review_score_decline": -8,
            "sell_score_threshold": 58,
            "remove_score_threshold": 60,
            "minimum_buy_confidence": 0.70,
            "minimum_strong_buy_confidence": 0.80,
            "minimum_buy_data_quality": 0.65,
            "minimum_strong_buy_data_quality": 0.75,
            "data_blocked_quality_threshold": 0.40,
            "high_risk_flag_count": 3,
            "weak_outcome_return": -0.05,
            "weak_outcome_drawdown": -0.10,
            "earnings_watch_days": 7,
            "severe_score_decline": -12,
        },
        "scoring": {
            "positive_driver_min_for_buy": 2,
            "positive_driver_min_for_strong_buy": 3,
            "negative_driver_max_for_buy": 1,
            "negative_driver_max_for_strong_buy": 0,
            "severe_risk_blocks_buy": True,
            "data_issue_blocks_buy": True,
            "negative_catalyst_blocks_buy": True,
            "upcoming_earnings_can_force_review": True,
        },
        "safety": {"manual_confirmation_required": True},
    }
    path = temp / "signal_config.json"
    _write_json(path, config)
    return path


def _write_json(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload), encoding="utf-8")
