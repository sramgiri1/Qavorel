import json
from types import SimpleNamespace

import pytest

from projects.alphahunter.automation import _runner_impl
from projects.alphahunter.automation import earnings_calendar_mode as mode


@pytest.fixture(autouse=True)
def _patch_quality_outputs(monkeypatch, tmp_path):
    monkeypatch.setattr(mode, "QUALITY_JSON", tmp_path / "latest_earnings_quality.json")
    monkeypatch.setattr(mode, "QUALITY_HTML", tmp_path / "latest_earnings_quality.html")


def _args(**overrides):
    data = {
        "earnings_date": "2026-06-04",
        "earnings_calendar_source": "nasdaq",
        "earnings_session": "all",
        "earnings_top_n": 25,
        "earnings_min_dollar_volume": 10_000_000,
        "earnings_min_price": 5,
        "earnings_max_spread_bps": None,
        "earnings_no_hold_through_event": True,
        "earnings_risk_mode": "conservative",
        "earnings_analysis_only": True,
        "earnings_allow_sandbox_paper": False,
        "earnings_include_unknown_time": True,
        "earnings_seed_tickers": None,
        "earnings_merge_with_sp500": False,
        "earnings_output_only": False,
        "max_fmp_calls": 25,
        "preview_digest": True,
        "preview_interactive_report": False,
        "sandbox_paper_ready_now": False,
        "sandbox_paper_quantity": 10,
        "sandbox_paper_max_orders": None,
        "sandbox_paper_preview_only": True,
        "confirm_sandbox_batch_place": False,
        "send_sandbox_order_email": False,
        "cancel_sandbox_orders_after_place": False,
        "send_digest_test": False,
        "skip_email": False,
        "plain_text_email": False,
        "dry_run": True,
    }
    data.update(overrides)
    return SimpleNamespace(**data)


def _analysis():
    return {
        "generated_at": "2026-06-03T12:00:00Z",
        "mode": "earnings_calendar",
        "target_date": "2026-06-04",
        "source": "nasdaq",
        "session": "all",
        "top_n": 25,
        "events": [{"ticker": "AAPL", "company_name": "Apple Inc.", "report_date": "2026-06-04", "report_time": "afterhours"}],
        "candidates": [
            {
                "rank": 1,
                "ticker": "AAPL",
                "company_name": "Apple Inc.",
                "report_date": "2026-06-04",
                "report_time": "afterhours",
                "current_price": 200.0,
                "liquidity_status": "passed",
                "setup_score": 80,
                "earnings_risk_mode": "conservative",
                "hold_through_status": "no_hold_through_event_enabled",
                "final_action": "analysis_only",
                "readiness_badge": "Watch-First",
                "source_confidence": "confirmed",
            }
        ],
        "diagnostics": {"normalized_event_count": 1, "sandbox_eligible_count": 0},
        "warnings": [],
        "errors": [],
        "success": True,
    }


def _planned_candidate(**overrides):
    data = {
        "rank": 1,
        "ticker": "AAPL",
        "company_name": "Apple Inc.",
        "report_date": "2026-06-04",
        "report_time": "afterhours",
        "current_price": 200.0,
        "liquidity_status": "passed",
        "bucket": "eligible_setup",
        "final_action": "setup_review",
        "user_facing_action": "Eligible setup - review event risk",
        "setup_engine_status": "full",
        "setup_plan_status": "generated",
        "setup_score_source": "full setup engine",
        "setup_score": 88,
        "entry_zone": "$198.00 - $202.00",
        "target_1": 212.0,
        "target_2": 224.0,
        "invalidation": 192.0,
        "reward_risk": 3.0,
        "rr_from_current_price_to_target_2": 3.0,
        "time_horizon": "1-5 trading days",
        "activation_trigger": "Review after event timing and fresh quote confirmation.",
        "atr_check": "Realistic",
        "volume_confirmation": "Positive",
        "relative_strength": "Outperforming",
        "quote_provider": "yfinance",
        "quote_freshness_status": "fresh",
        "ohlcv_provider": "local_cache",
        "ohlcv_freshness_status": "fresh",
        "technical_refresh_status": "succeeded",
        "setup_plan_source": "earnings_ohlcv_refresh",
        "news_gate_status": "passed",
        "catalyst_risk_label": "No Recent Material News",
        "latest_news_checked": True,
        "source_confidence": "confirmed",
    }
    data.update(overrides)
    return data


def test_earnings_mode_writes_digest_with_earnings_section_only(monkeypatch, tmp_path):
    monkeypatch.setattr(mode, "run_earnings_calendar_analysis", lambda **kwargs: _analysis())
    result = mode.run_earnings_calendar_mode(
        {"automation_output_dir": str(tmp_path / "automation"), "email": {"enabled": False}},
        _args(),
        started_at="2026-06-03T12:00:00Z",
        run_id="RUN",
        provider_mode="live",
    )
    assert result["status"] == "earnings_calendar_preview"
    digest = json.loads((tmp_path / "automation" / "digests" / "latest_email_digest.json").read_text())
    assert digest["email_mode"] == "earnings_calendar"
    section_ids = [section["section_id"] for section in digest["sections"]]
    assert section_ids == ["earnings_candidates"]
    assert "sp500_movers" not in section_ids
    assert "emerging_leaders" not in section_ids


def test_earnings_email_sections_plan_fields_and_blocked_summary():
    analysis = {
        **_analysis(),
        "summary_counts": {
            "events_found": 3,
            "candidates_considered": 3,
            "liquidity_passed": 2,
            "full_setup_plans_generated": 1,
            "news_checked": 1,
            "news_skipped_early_block": 1,
            "sandbox_eligible": 0,
            "production_live_orders_placed": 0,
        },
        "candidates": [
            _planned_candidate(),
            {
                **_planned_candidate(
                    ticker="MSFT",
                    company_name="Microsoft Corp.",
                    bucket="analysis_only_event_risk",
                    final_action="blocked_hold_through_event",
                    user_facing_action="Analysis only - earnings event risk active",
                    eligible_for_email_main_cards=False,
                )
            },
            {
                "rank": 3,
                "ticker": "LOWP",
                "company_name": "Low Price",
                "bucket": "blocked_low_price",
                "final_action": "blocked_low_price",
                "user_facing_action": "Blocked - below minimum price",
                "current_price": 3.0,
                "liquidity_status": "blocked_low_price",
                "eligible_for_setup_engine": False,
                "eligible_for_news_check": False,
                "setup_score": None,
                "setup_score_source": "not evaluated",
                "news_check_status": "not_checked_early_block",
                "news_gate_status": "not_checked_early_block",
            },
        ],
    }
    html = mode.render_earnings_email_html(analysis, subject="Qavorel Earnings Calendar Brief - Tomorrow - 2026-06-04")
    assert "Eligible Earnings Setups" in html
    assert "Entry zone" in html
    assert "$198.00 - $202.00" in html
    assert "Target 1" in html
    assert "Target 2" in html
    assert "Invalidation" in html
    assert "Reward/Risk" in html
    assert "Analysis Only - Event Risk" in html
    assert "Blocked Candidates Summary" in html
    assert "Blocked - below minimum price" in html
    assert "LOWP" in html
    assert "blocked_low_price" not in html
    assert "analysis_only" not in html
    assert "News not checked for 1 early-blocked candidate" in html


def test_earnings_email_has_distinct_setup_unavailable_section():
    analysis = {
        **_analysis(),
        "summary_counts": {
            "events_found": 2,
            "candidates_considered": 2,
            "liquidity_passed": 2,
            "full_setup_plans_generated": 1,
            "setup_not_available_count": 1,
            "news_checked": 1,
            "news_skipped_early_block": 0,
            "sandbox_eligible": 0,
            "production_live_orders_placed": 0,
        },
        "candidates": [
            _planned_candidate(),
            {
                "rank": 2,
                "ticker": "MISS",
                "company_name": "Missing Plan",
                "report_date": "2026-06-04",
                "report_time": "afterhours",
                "current_price": 55.0,
                "liquidity_status": "passed",
                "bucket": "setup_not_available",
                "final_action": "blocked_invalid_plan",
                "user_facing_action": "Setup not available - analysis only",
                "setup_plan_status": "setup_not_available",
                "setup_unavailable_reason": "OHLCV refresh failed",
                "setup_not_available_missing_fields": ["ATR", "entry zone"],
                "quote_provider": "yfinance",
                "quote_freshness_status": "fresh",
                "ohlcv_provider": "unavailable",
                "ohlcv_freshness_status": "unavailable",
                "ohlcv_refresh_attempted": True,
                "technical_refresh_status": "skipped",
                "news_gate_status": "passed",
                "catalyst_risk_label": "No Recent Material News",
            },
        ],
    }

    html = mode.render_earnings_email_html(analysis, subject="Qavorel Earnings Calendar Brief - Tomorrow - 2026-06-04")

    assert "Setup Not Available" in html
    assert "MISS" in html
    assert "OHLCV refresh failed" in html
    assert "ATR, entry zone" in html


def test_earnings_merge_with_sp500_writes_merge_sections(monkeypatch, tmp_path):
    monkeypatch.setattr(mode, "run_earnings_calendar_analysis", lambda **kwargs: _analysis())
    monkeypatch.setattr(
        mode,
        "run_sp500_nightly_outputs",
        lambda *args, **kwargs: {
            "movers": {"movers": [{"ticker": "AAPL", "company_name": "Apple Inc.", "mover_score": 90}]},
            "picks": {"top5": [{"ticker": "NVDA", "company_name": "NVIDIA", "top5_score": 87}]},
            "emerging_leaders": {"emerging_leaders": []},
            "warnings": [],
            "errors": [],
        },
    )
    result = mode.run_earnings_calendar_mode(
        {"automation_output_dir": str(tmp_path / "automation"), "email": {"enabled": False}},
        _args(earnings_merge_with_sp500=True),
        started_at="2026-06-03T12:00:00Z",
        run_id="RUN",
        provider_mode="live",
    )

    digest = json.loads((tmp_path / "automation" / "digests" / "latest_email_digest.json").read_text())
    section_ids = [section["section_id"] for section in digest["sections"]]
    assert result["status"] == "earnings_calendar_preview"
    assert digest["email_mode"] == "earnings_sp500_merge"
    assert section_ids == ["earnings_candidates", "sp500_movers", "sp500_top5", "earnings_sp500_overlap"]
    assert digest["earnings_merge"]["overlap_tickers"] == ["AAPL"]
    assert not any("not implemented" in item.lower() for item in result["warnings"])


def test_sandbox_paper_blocked_without_earnings_allow_flag(monkeypatch, tmp_path):
    monkeypatch.setattr(mode, "run_earnings_calendar_analysis", lambda **kwargs: _analysis())
    result = mode.run_earnings_calendar_mode(
        {"automation_output_dir": str(tmp_path / "automation"), "email": {"enabled": False}},
        _args(sandbox_paper_ready_now=True, earnings_allow_sandbox_paper=False),
        started_at="2026-06-03T12:00:00Z",
        run_id="RUN",
        provider_mode="live",
    )
    assert result["sandbox_paper"] == {}
    assert any("--earnings-allow-sandbox-paper" in item for item in result["warnings"])


def test_sandbox_paper_receives_earnings_digest_when_explicitly_allowed(monkeypatch, tmp_path):
    monkeypatch.setattr(mode, "run_earnings_calendar_analysis", lambda **kwargs: _analysis())
    called = {}

    def fake_pipeline(*args, **kwargs):
        called.update(kwargs)
        return {"status": "completed", "email_result": {"success": True, "sent": False}}

    monkeypatch.setattr("projects.alphahunter.trading.sandbox_paper_pipeline.run_sandbox_paper_pipeline", fake_pipeline)
    result = mode.run_earnings_calendar_mode(
        {"automation_output_dir": str(tmp_path / "automation"), "email": {"enabled": False}},
        _args(sandbox_paper_ready_now=True, earnings_allow_sandbox_paper=True),
        started_at="2026-06-03T12:00:00Z",
        run_id="RUN",
        provider_mode="live",
    )
    assert result["sandbox_paper"]["status"] == "completed"
    assert called["sections"] == "market"
    assert called["mode_label"] == "earnings_calendar"
    assert called["digest_json_path"].endswith("latest_email_digest.json")


def test_earnings_preview_honors_live_provider_mode():
    args = _args(earnings_date="tomorrow", preview_digest=True)
    args.provider_mode = "live"
    assert _runner_impl._provider_mode_for_command(args, {"provider_runtime": {"default_provider_mode": "cache-first"}}) == "live"


def test_earnings_output_only_does_not_mask_source_failure(monkeypatch, tmp_path):
    failed = _analysis()
    failed["success"] = False
    failed["errors"] = ["earnings calendar source failed"]
    monkeypatch.setattr(mode, "run_earnings_calendar_analysis", lambda **kwargs: failed)
    result = mode.run_earnings_calendar_mode(
        {"automation_output_dir": str(tmp_path / "automation"), "email": {"enabled": False}},
        _args(earnings_output_only=True),
        started_at="2026-06-03T12:00:00Z",
        run_id="RUN",
        provider_mode="local-outputs-only",
    )
    assert result["status"] == "earnings_calendar_failed"
