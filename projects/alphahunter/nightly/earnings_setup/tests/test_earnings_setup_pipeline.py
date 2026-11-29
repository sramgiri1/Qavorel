from datetime import datetime, timedelta, timezone

from projects.alphahunter.nightly.earnings_setup import earnings_setup_pipeline as pipeline


def _history(days: int = 120, *, start: float = 180.0):
    today = datetime.now(timezone.utc).date()
    end = today
    while end.weekday() >= 5:
        end -= timedelta(days=1)
    dates = []
    date_value = end
    while len(dates) < days:
        if date_value.weekday() < 5:
            dates.append(date_value)
        date_value -= timedelta(days=1)
    dates.reverse()
    rows = []
    current = start
    for date_value in dates:
        current += 0.15
        rows.append(
            {
                "date": date_value.isoformat(),
                "open": round(current - 0.4, 2),
                "high": round(current + 1.2, 2),
                "low": round(current - 1.4, 2),
                "close": round(current, 2),
                "adjusted_close": round(current, 2),
                "volume": 1_500_000 + len(rows) * 1000,
            }
        )
    return rows


def _candidate(**overrides):
    data = {
        "ticker": "AAPL",
        "company_name": "Apple Inc.",
        "report_date": "2026-06-04",
        "report_time": "afterhours",
        "source": "nasdaq",
        "source_confidence": "confirmed",
        "current_price": 200.0,
        "liquidity_status": "passed",
        "quote_freshness_status": "fresh",
        "eligible_for_setup_engine": True,
        "price_history": _history(),
        "final_action": "analysis_only",
        "setup_score": 75,
        "warnings": [],
        "errors": [],
    }
    data.update(overrides)
    return data


def _full_card(**overrides):
    data = {
        "ticker": "AAPL",
        "company_name": "Apple Inc.",
        "plan_status": "generated",
        "current_price": 200.0,
        "ideal_entry_low": 198.0,
        "ideal_entry_high": 202.0,
        "target_1": 212.0,
        "target_2": 224.0,
        "invalidation_level": 192.0,
        "reward_risk_target_2": 3.0,
        "time_horizon": "1-5 trading days",
        "atr_check_label": "Realistic",
        "volume_confirmation_label": "Positive",
        "relative_strength_label": "Outperforming",
        "setup_quality_score": 88,
        "plan_status_detail": "Entry Zone Active",
    }
    data.update(overrides)
    return data


def test_full_setup_engine_output_replaces_lightweight_score_and_preserves_earnings_metadata(monkeypatch, tmp_path):
    _patch_config(monkeypatch, tmp_path)
    monkeypatch.setattr(pipeline, "_build_card", lambda *args, **kwargs: _full_card(setup_quality_score=91))

    payload = pipeline.run_earnings_setup_pipeline([_candidate()], allow_sandbox_paper=False)
    row = payload["candidates"][0]

    assert row["setup_engine_status"] == "full"
    assert row["setup_score"] == 91
    assert row["reward_risk"] == 3.0
    assert row["report_date"] == "2026-06-04"
    assert row["report_time"] == "afterhours"
    assert row["source_confidence"] == "confirmed"
    assert row["setup_engine_fallback_used"] is False


def test_partial_setup_engine_fallback_marks_analysis_only(monkeypatch, tmp_path):
    _patch_config(monkeypatch, tmp_path)
    monkeypatch.setattr(pipeline, "_build_card", lambda *args, **kwargs: _full_card(plan_status="generated", target_2=None))

    payload = pipeline.run_earnings_setup_pipeline([_candidate()], allow_sandbox_paper=True, risk_mode="normal")
    row = payload["candidates"][0]

    assert row["setup_engine_status"] == "partial"
    assert row["setup_engine_fallback_used"] is True
    assert row["final_action"] == "analysis_only"
    assert row["ready_to_enter"] is False


def test_liquidity_passed_candidate_refreshes_ohlcv_and_keeps_generated_plan_with_technical_label_fallbacks(monkeypatch, tmp_path):
    _patch_config(monkeypatch, tmp_path)
    monkeypatch.setattr(
        pipeline,
        "_build_card",
        lambda *args, **kwargs: _full_card(volume_confirmation_label="Unknown", relative_strength_label="Unknown"),
    )

    payload = pipeline.run_earnings_setup_pipeline([_candidate()], allow_sandbox_paper=False)
    row = payload["candidates"][0]

    assert row["ohlcv_refresh_attempted"] is True
    assert row["ohlcv_freshness_status"] == "fresh"
    assert row["technical_refresh_status"] == "succeeded"
    assert row["setup_engine_status"] == "full"
    assert row["setup_plan_available"] is True
    assert row["volume_confirmation_label"] != "Unknown"
    assert row["relative_strength_label"] != "Unknown"
    assert row["event_risk_action"] == "Analysis only - no-hold-through earnings rule active"


def test_early_blocked_candidate_skips_ohlcv_refresh_and_setup_engine(monkeypatch, tmp_path):
    _patch_config(monkeypatch, tmp_path)
    monkeypatch.setattr(pipeline, "_build_card", lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("setup engine should not run")))

    payload = pipeline.run_earnings_setup_pipeline(
        [
            _candidate(
                ticker="LOWP",
                final_action="blocked_low_price",
                liquidity_status="blocked_low_price",
                eligible_for_setup_engine=False,
                setup_score=None,
            )
        ]
    )
    row = payload["candidates"][0]

    assert row["ohlcv_refresh_attempted"] is False
    assert row["ohlcv_freshness_status"] == "not_checked_early_block"
    assert row["technical_refresh_status"] == "skipped"
    assert row["setup_engine_status"] == "unavailable"


def test_final_quote_reanchors_ready_state_outside_entry_zone(monkeypatch, tmp_path):
    _patch_config(monkeypatch, tmp_path)
    monkeypatch.setattr(
        pipeline,
        "_build_card",
        lambda *args, **kwargs: _full_card(
            ideal_entry_low=180.0,
            ideal_entry_high=190.0,
            target_1=220.0,
            target_2=240.0,
            invalidation_level=170.0,
            plan_status_detail="Entry Zone Active",
        ),
    )

    payload = pipeline.run_earnings_setup_pipeline([_candidate(current_price=205.0)], allow_sandbox_paper=False)
    row = payload["candidates"][0]

    assert row["setup_plan_available"] is True
    assert row["readiness_badge"] == "Wait for Pullback"
    assert row["ready_to_enter"] is False


def test_sandbox_eligibility_requires_full_setup_engine_output(monkeypatch, tmp_path):
    _patch_config(monkeypatch, tmp_path)
    monkeypatch.setattr(pipeline, "_build_card", lambda *args, **kwargs: _full_card())

    payload = pipeline.run_earnings_setup_pipeline([_candidate()], allow_sandbox_paper=True, risk_mode="normal")
    row = payload["candidates"][0]

    assert row["setup_engine_status"] == "full"
    assert row["final_action"] == "sandbox_place_eligible"
    assert row["ready_to_enter"] is True
    assert payload["quality"]["status"] == "passed"


def test_blocked_candidate_does_not_become_sandbox_eligible(monkeypatch, tmp_path):
    _patch_config(monkeypatch, tmp_path)
    monkeypatch.setattr(pipeline, "_build_card", lambda *args, **kwargs: _full_card())

    payload = pipeline.run_earnings_setup_pipeline([_candidate(final_action="blocked_hold_through_event")], allow_sandbox_paper=True, risk_mode="normal")
    row = payload["candidates"][0]

    assert row["setup_engine_status"] == "full"
    assert row["final_action"] == "blocked_hold_through_event"
    assert row["ready_to_enter"] is False


def _patch_config(monkeypatch, tmp_path):
    monkeypatch.setattr(
        pipeline,
        "load_earnings_setup_config",
        lambda config_path=None: {"input_files": {}, "earnings_setup": {"output_dir": str(tmp_path)}},
    )
