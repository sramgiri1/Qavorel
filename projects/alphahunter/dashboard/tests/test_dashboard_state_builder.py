from __future__ import annotations

import json
from pathlib import Path

from projects.alphahunter.dashboard.dashboard_state_builder import build_dashboard_state


def test_dashboard_state_builds_from_real_artifacts(tmp_path: Path) -> None:
    root = tmp_path / "output"
    _write(root / "automation/latest_automation_log.json", {"status": "success", "run_id": "run-1", "provider_mode": "live", "selection_mode": "live-first"})
    _write(root / "trading/execution_fill/latest_execution_fill.json", {"execution_mode": "sandbox_place", "execution_requested_count": 5, "tickets_built": 3, "search_terminal_status": "exhausted_all_candidate_producers", "placement_release_status": "blocked_partial_batch"})
    _write(root / "trading/execution_fill/latest_execution_rejections.json", {"rejections": [{"ticker": "XYZ", "primary_reason": "outside_entry_zone"}]})
    _write(root / "trading/execution_fill/latest_execution_evidence.json", {"evidence": [{"ticker": "ABC", "execution_eligibility": "eligible", "news_gate_status": "passed", "plan_status": "Entry Zone Active"}]})
    _write(root / "trading/sandbox_paper/latest_sandbox_paper_orders.json", {"orders": [], "live_orders_placed": 0, "production_endpoint_used": False})
    _write(root / "trading/sandbox_paper/latest_portfolio_performance_snapshot.json", {"portfolio": {"total_unrealized_pnl": 10, "total_return_pct": 1.2}, "positions": [{"ticker": "ABC", "quantity": 10, "last_price": 11, "current_value": 110}]})
    _write(root / "data/earnings_calendar/latest_earnings_summary.json", {"summary_counts": {"events_found": 1, "candidates_considered": 1, "liquidity_passed": 1, "full_setup_plans_generated": 0, "news_checked": 1}, "target_date": "2026-06-08"})
    _write(root / "nightly/sentiment/latest_market_sentiment.json", {"market_regime_label": "Constructive", "market_sentiment_score": 55, "vix_level": 15})
    _write(root / "nightly/sentiment/latest_sector_sentiment.json", {"sectors": [{"sector_name": "Technology", "sector_sentiment_score": 40}]})
    _write(root / "automation/smart_profiles/latest_profile_doctor.json", {"checks": [{"name": "live_trading_locked", "passed": True}]})
    _write(root / "analysis/ticker/CRDO/latest_ticker_analysis.json", {"ticker": "CRDO", "trade_action": "Research only", "market_regime_label": "Constructive"})
    (root / "analysis/ticker/CRDO/latest_ticker_analysis.html").write_text("<html>CRDO</html>", encoding="utf-8")

    state = build_dashboard_state(data_mode="real_artifacts", artifact_root=root)
    payload = state.to_dict()

    assert payload["dashboard_mode"] == "real_artifacts"
    assert payload["latest_run_summary"]["run_id"] == "run-1"
    assert payload["executionFill"]["requested"] == 5
    assert payload["executionFill"]["eligibleTickets"] == 3
    assert payload["analyze"]["latestReports"][0]["ticker"] == "CRDO"
    assert payload["earnings"]["liquidityPassed"] == 1
    assert payload["sentiment"]["marketRegime"] == "Constructive"
    assert payload["live_trading_status"] == "locked"
    assert payload["production_place_enabled"] is False


def test_dashboard_state_builds_from_mock_data() -> None:
    state = build_dashboard_state(data_mode="mock_data")
    assert state.dashboard_mode == "mock_data"
    assert state.live_trading_status == "locked"


def _write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")
