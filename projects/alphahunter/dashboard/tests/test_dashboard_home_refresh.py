from __future__ import annotations

import json
from pathlib import Path

from projects.alphahunter.dashboard.dashboard_action_runner import DashboardActionRunnerConfig, build_dashboard_command, run_dashboard_action
from projects.alphahunter.dashboard.dashboard_action_types import DashboardActionRequest
from projects.alphahunter.dashboard.dashboard_quality import run_dashboard_quality
from projects.alphahunter.dashboard.dashboard_renderer import generate_dashboard
from projects.alphahunter.dashboard.dashboard_state_builder import build_dashboard_state


def test_home_state_includes_command_center_widgets(tmp_path: Path) -> None:
    root = tmp_path / "output"
    _write(root / "nightly/market_pulse/latest_spy_live.json", {"symbol": "SPY", "price": 543.21, "change_pct": 0.42, "provider": "yfinance", "freshness_status": "fresh"})
    _write(root / "nightly/market_pulse/latest_index_snapshot.json", {"items": [{"symbol": "SPY", "price": 543.21, "change_pct": 0.42, "provider": "yfinance", "freshness_status": "fresh"}]})
    _write(root / "nightly/market_pulse/latest_market_movers.json", {"movers": [{"ticker": "MRVL", "price": 80.0, "change_pct": 5.2, "provider": "yfinance", "freshness_status": "fresh"}]})
    _write(root / "nightly/market_pulse/latest_market_losers.json", {"losers": [{"ticker": "XYZ", "price": 10.0, "change_pct": -4.0, "provider": "yfinance", "freshness_status": "fresh"}]})
    _write(root / "nightly/market_pulse/latest_market_news.json", {"news": [{"headline": "Market headline", "provider": "yfinance", "freshness_status": "fresh"}]})
    _write(root / "nightly/market_pulse/latest_sp500_news.json", {"news": [{"headline": "S&P headline", "provider": "yfinance", "freshness_status": "fresh"}]})
    _write(root / "nightly/market_pulse/latest_sector_news.json", {"items": [{"sector": "Technology", "headline": "Sector headline", "provider": "yfinance", "freshness_status": "fresh"}]})
    _write(root / "nightly/market_pulse/latest_market_pulse.json", {"generated_at": "2026-06-05T12:00:00Z"})
    _write(root / "trading/sandbox_paper/latest_portfolio_performance_snapshot.json", {"portfolio": {"total_unrealized_pnl": -12.5, "total_return_pct": -1.1}, "positions": [{"ticker": "AAPL"}]})
    _write(root / "trading/execution_fill/latest_execution_fill.json", {"execution_requested_count": 5, "tickets_built": 5, "search_terminal_status": "filled"})
    _write(root / "nightly/sentiment/latest_market_sentiment.json", {"market_regime_label": "Mixed", "market_sentiment_score": 8, "vix_level": 14})
    _write(root / "nightly/sentiment/latest_sector_sentiment.json", {"sectors": [{"sector_name": "Technology", "sector_sentiment_score": 40}]})

    payload = build_dashboard_state(data_mode="real_artifacts", artifact_root=root).to_dict()
    home = payload["home"]

    assert home["spyLive"]["symbol"] == "SPY"
    assert home["marketMovers"][0]["ticker"] == "MRVL"
    assert home["marketLosers"][0]["ticker"] == "XYZ"
    assert home["marketNews"][0]["headline"] == "Market headline"
    assert home["sp500News"][0]["headline"] == "S&P headline"
    assert home["sectorNews"][0]["sector"] == "Technology"
    assert home["sandboxPLCard"]["state"] == "negative"
    assert home["livePLCard"]["status"] == "N/A - Live Locked"


def test_refresh_home_data_action_is_safe_dry_run() -> None:
    command = build_dashboard_command("refresh_home_data", {"provider_mode": "live"}, dry_run=True)
    args = " ".join(command.args)
    assert "dashboard_home_refresh" in args
    assert command.broker_place_expected is False
    assert command.production_endpoint_expected is False

    result = run_dashboard_action(
        DashboardActionRequest(action_type="refresh_home_data", payload={"provider_mode": "live"}, action_id="home-refresh-test"),
        config=DashboardActionRunnerConfig(dry_run=True, auto_refresh_after_action=False),
    )
    assert result.status == "completed"
    assert result.broker_place_called is False
    assert result.production_endpoint_used is False
    assert result.live_orders_placed == 0


def test_home_quality_checks_generated_dashboard(tmp_path: Path) -> None:
    root = tmp_path / "output"
    _write(root / "nightly/market_pulse/latest_spy_live.json", {"symbol": "SPY", "price": 543.21, "change_pct": 0.42, "provider": "yfinance", "freshness_status": "fresh"})
    _write(root / "nightly/market_pulse/latest_market_movers.json", {"movers": [{"ticker": "MRVL", "price": 80.0, "change_pct": 5.2, "provider": "yfinance", "freshness_status": "fresh"}]})
    _write(root / "nightly/market_pulse/latest_market_losers.json", {"losers": [{"ticker": "XYZ", "price": 10.0, "change_pct": -4.0, "provider": "yfinance", "freshness_status": "fresh"}]})
    _write(root / "nightly/market_pulse/latest_market_news.json", {"news": [{"headline": "Market headline", "provider": "yfinance", "freshness_status": "fresh"}]})
    _write(root / "nightly/market_pulse/latest_sp500_news.json", {"news": [{"headline": "S&P headline", "provider": "yfinance", "freshness_status": "fresh"}]})
    _write(root / "nightly/market_pulse/latest_sector_news.json", {"items": [{"sector": "Technology", "headline": "Sector headline", "provider": "yfinance", "freshness_status": "fresh"}]})
    output_dir = tmp_path / "dashboard"
    outputs = generate_dashboard(output_dir=output_dir, data_mode="real_artifacts", artifact_root=root)

    quality = run_dashboard_quality(html_path=outputs["html"], js_path=outputs["js"], data_path=outputs["data"], write=False)
    failed = [item["name"] for item in quality["checks"] if item["status"] == "failed"]
    assert not failed


def _write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")
