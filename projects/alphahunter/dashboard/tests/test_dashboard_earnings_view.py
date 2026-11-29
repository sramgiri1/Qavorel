from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

from projects.alphahunter.dashboard.dashboard_quality import run_dashboard_quality
from projects.alphahunter.dashboard.dashboard_renderer import generate_dashboard
from projects.alphahunter.dashboard.dashboard_state_builder import build_dashboard_state


def test_earnings_workbench_groups_event_risk_and_blocked_candidates(tmp_path: Path) -> None:
    root = tmp_path / "output"
    target = (date.today() + timedelta(days=1)).isoformat()
    _write(
        root / "data/earnings_calendar/latest_earnings_summary.json",
        {
            "target_date": target,
            "summary_counts": {
                "events_found": 3,
                "candidates_considered": 3,
                "liquidity_passed": 2,
                "full_setup_plans_generated": 0,
                "news_checked": 1,
                "production_live_orders_placed": 0,
            },
        },
    )
    _write(
        root / "data/earnings_calendar/latest_earnings_candidates.json",
        {
            "target_date": target,
            "source": "nasdaq",
            "session": "all",
            "candidates": [
                {
                    "ticker": "AAPL",
                    "company_name": "Apple Inc.",
                    "report_date": target,
                    "report_time": "afterhours",
                    "liquidity_status": "passed",
                    "bucket": "setup_not_available",
                    "news_gate_status": "pending",
                    "current_price": 200,
                },
                {
                    "ticker": "LOWP",
                    "company_name": "Low Price Co",
                    "report_date": target,
                    "report_time": "unknown",
                    "liquidity_status": "failed",
                    "bucket": "blocked_low_price",
                    "current_price": 2,
                },
            ],
        },
    )
    _write(root / "data/earnings_calendar/latest_earnings_setup_diagnostics.json", {"attempts": [{"ticker": "AAPL", "setup_status": "failed", "missing_fields": ["entry zone"], "reason": "missing entry zone"}]})
    _write(root / "nightly/sentiment/latest_market_sentiment.json", {"market_regime_label": "Mixed", "spy_return_1d": 0.2, "vix_level": 16})
    _write(root / "nightly/sentiment/latest_sector_sentiment.json", {"sectors": [{"sector_name": "Technology", "sector_sentiment_score": 20}]})

    payload = build_dashboard_state(data_mode="real_artifacts", artifact_root=root).to_dict()
    earnings = payload["earnings"]

    assert earnings["controlDefaults"]["date"] == target
    assert earnings["no_hold_through"] is True
    assert earnings["analysis_only_candidates"][0]["ticker"] == "AAPL"
    assert earnings["analysis_only_candidates"][0]["final_action"] == "Analysis only - no-hold-through rule active"
    assert earnings["analysis_only_candidates"][0]["sandbox_preview_possible"] is False
    assert earnings["blocked_groups"][0]["reason"] == "Blocked - below minimum price"
    assert "Liquidity passed candidates did not receive setup plans" in " ".join(earnings["warnings"])
    assert earnings["live_orders_count"] == 0


def test_earnings_dashboard_quality_requires_workbench_controls(tmp_path: Path) -> None:
    outputs = generate_dashboard(output_dir=tmp_path / "dashboard", data_mode="mock_data")
    quality = run_dashboard_quality(html_path=outputs["html"], js_path=outputs["js"], data_path=outputs["data"], write=False)

    assert quality["status"] == "passed"
    check_names = {item["name"] for item in quality["checks"] if item["status"] == "passed"}
    assert "earnings_page_has_date_picker" in check_names
    assert "earnings_page_has_analyze_button" in check_names
    assert "earnings_grouped_sections_present" in check_names
    assert "earnings_compact_empty_state" in check_names
    assert "earnings_result_context_present" in check_names
    assert "earnings_ticker_analysis_row_action" in check_names
    assert "earnings_post_event_empty_explained" in check_names


def _write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")
