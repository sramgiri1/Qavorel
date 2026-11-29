import json
from datetime import date, timedelta
from pathlib import Path

from projects.alphahunter.nightly.core_watchlist.top5_selector import _relative_window_label, _setup_quality, select_sp500_top5


def _write(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_sp500_top5_selects_five_and_excludes_blocked_or_invalid(tmp_path):
    core = []
    sectors = ["Technology", "Technology", "Technology", "Technology", "Technology", "Industrials", "Health Care", "Financials"]
    for index, sector in enumerate(sectors, start=1):
        ticker = f"T{index}"
        core.append(
            {
                "ticker": ticker,
                "company_name": f"{ticker} Corp",
                "sector": sector,
                "sp500_member": True,
                "selected": True,
                "latest_price": 100 + index,
                "core_watchlist_score": 95 - index,
                "data_reliability_score": 90,
            }
        )
    core_path = tmp_path / "core.json"
    plans_path = tmp_path / "plans.json"
    signals_path = tmp_path / "signals.json"
    technical_path = tmp_path / "technical.json"
    freshness_path = tmp_path / "freshness.json"
    _write(core_path, {"selected": core})
    _write(
        plans_path,
        {
            "cards": [
                {
                    "ticker": "T1",
                    "plan_validation_status": "invalid",
                    "current_price": 101,
                    "setup_type": "Breakout",
                },
                _complete_plan("T4", 104),
                _complete_plan("T5", 105),
                _complete_plan("T6", 106),
                _complete_plan("T7", 107),
                _complete_plan("T8", 108),
                {"ticker": "T3", "company_name": "T3 Corp", "signal": "BUY", "setup_type": "Pullback", "current_price": 103},
            ]
        },
    )
    _write(
        signals_path,
        {
            "signals": [
                {"ticker": "T1", "signal": "BUY", "brain_v2_score": 90, "data_reliability_score": 90},
                {"ticker": "T2", "signal": "DATA_BLOCKED", "brain_v2_score": 95, "data_reliability_score": 90},
                {"ticker": "T3", "signal": "BUY", "brain_v2_score": 90, "data_reliability_score": 90},
                {"ticker": "T4", "signal": "BUY", "brain_v2_score": 88, "data_reliability_score": 90},
                {"ticker": "T5", "signal": "WATCH", "brain_v2_score": 80, "data_reliability_score": 90},
                {"ticker": "T6", "signal": "WATCH", "brain_v2_score": 78, "data_reliability_score": 90},
                {"ticker": "T7", "signal": "WATCH", "brain_v2_score": 76, "data_reliability_score": 90},
                {"ticker": "T8", "signal": "WATCH", "brain_v2_score": 74, "data_reliability_score": 90},
            ]
        },
    )
    _write(technical_path, {"composites": [{"ticker": f"T{idx}", "technical_confirmation_label": "Positive Technical Confirmation", "volume_confirmation_score": 80} for idx in range(4, 9)]})
    _write(freshness_path, {"records": []})

    result = select_sp500_top5(
        top_n=5,
        inputs={
            "core_watchlist_json": str(core_path),
            "research_plans_json": str(plans_path),
            "directional_signals_json": str(signals_path),
            "technical_signals_json": str(technical_path),
            "freshness_json": str(freshness_path),
        },
        output_dir=tmp_path / "out",
    )

    selected = result["top5"]
    assert len(selected) == 5
    assert "T1" not in {row["ticker"] for row in selected}
    assert "T2" not in {row["ticker"] for row in selected}
    assert "T3" not in {row["ticker"] for row in selected}
    assert result["pending_candidates"][0]["ticker"] == "T3"
    assert max(result["summary"]["sector_counts"].values()) <= 2
    assert result["summary"]["provider_calls_made"] == 0
    assert result["summary"]["fmp_calls_made"] == 0
    assert Path(result["output_paths"]["sp500_top5_json"]).exists()
    assert Path(result["output_paths"]["sp500_top5_html"]).exists()
    assert "sp500_top5_md" not in result["output_paths"]


def test_sp500_top5_preserves_raw_signal_and_adds_display_label(tmp_path):
    core_path = tmp_path / "core.json"
    plans_path = tmp_path / "plans.json"
    signals_path = tmp_path / "signals.json"
    technical_path = tmp_path / "technical.json"
    freshness_path = tmp_path / "freshness.json"
    _write(core_path, {"selected": [{"ticker": "AAA", "company_name": "AAA Corp", "sector": "Industrials", "latest_price": 42, "core_watchlist_score": 90, "selected": True}]})
    _write(plans_path, {"cards": []})
    _write(signals_path, {"signals": [{"ticker": "AAA", "signal": "SELL_REVIEW", "brain_v2_score": 75}]})
    _write(technical_path, {"composites": []})
    _write(freshness_path, {"records": []})

    result = select_sp500_top5(
        top_n=1,
        inputs={
            "core_watchlist_json": str(core_path),
            "research_plans_json": str(plans_path),
            "directional_signals_json": str(signals_path),
            "technical_signals_json": str(technical_path),
            "freshness_json": str(freshness_path),
        },
        output_dir=tmp_path / "out",
    )

    assert result["top5"] == []
    item = result["pending_candidates"][0]
    assert item["signal"] == "SELL_REVIEW"
    assert item["signal_display"] == "Sell Review"
    assert item["completion_status"] == "incomplete"
    assert "missing_research_plan" in item["completion_reasons"]


def test_sp500_top5_repairs_missing_research_plan_from_local_ohlcv(tmp_path):
    cache_path = tmp_path / "aapl_cache.json"
    _write_price_cache(cache_path, "AAPL", base=180)
    core_path = tmp_path / "core.json"
    plans_path = tmp_path / "plans.json"
    signals_path = tmp_path / "signals.json"
    technical_path = tmp_path / "technical.json"
    freshness_path = tmp_path / "freshness.json"
    _write(
        core_path,
        {
            "selected": [
                {
                    "ticker": "AAPL",
                    "company_name": "Apple Inc.",
                    "sector": "Information Technology",
                    "selected": True,
                    "sp500_member": True,
                    "core_watchlist_score": 91,
                    "latest_price": 190,
                    "source_paths": {"provider_cache": str(cache_path)},
                }
            ]
        },
    )
    _write(plans_path, {"cards": []})
    _write(signals_path, {"signals": [{"ticker": "AAPL", "signal": "WATCH", "brain_v2_score": 72, "data_reliability_score": 80}]})
    _write(technical_path, {"composites": [{"ticker": "AAPL", "technical_confirmation_label": "Positive Technical Confirmation"}]})
    _write(freshness_path, {"records": []})

    result = select_sp500_top5(
        top_n=1,
        inputs={
            "core_watchlist_json": str(core_path),
            "research_plans_json": str(plans_path),
            "directional_signals_json": str(signals_path),
            "technical_signals_json": str(technical_path),
            "freshness_json": str(freshness_path),
        },
        output_dir=tmp_path / "out",
    )

    assert len(result["top5"]) == 1
    pick = result["top5"][0]
    assert pick["complete_research_setup"] is True
    assert pick["entry_zone"]
    assert pick["target_1"] is not None
    assert pick["target_2"] is not None
    assert pick["invalidation"] is not None
    assert pick["reward_risk"]
    assert pick["relative_strength"] == "Benchmark unavailable"
    assert pick["volume_confirmation"] != "Unknown"
    assert result["summary"]["research_plan_repair_attempted"] is True
    assert result["summary"]["research_plan_repair_success_count"] == 1
    assert result["summary"]["volume_confirmation_fallback_used"] is True
    assert Path(result["output_paths"]["sp500_pick_gate_diagnostics_html"]).exists()


def test_sp500_top5_zero_picks_writes_gate_diagnostics(tmp_path):
    core_path = tmp_path / "core.json"
    plans_path = tmp_path / "plans.json"
    signals_path = tmp_path / "signals.json"
    technical_path = tmp_path / "technical.json"
    freshness_path = tmp_path / "freshness.json"
    _write(core_path, {"selected": [{"ticker": "AAA", "company_name": "AAA Corp", "sector": "Financials", "sp500_member": True, "selected": True, "core_watchlist_score": 80}]})
    _write(plans_path, {"cards": []})
    _write(signals_path, {"signals": [{"ticker": "AAA", "signal": "WATCH"}]})
    _write(technical_path, {"composites": []})
    _write(freshness_path, {"records": []})

    result = select_sp500_top5(
        top_n=1,
        inputs={
            "core_watchlist_json": str(core_path),
            "research_plans_json": str(plans_path),
            "directional_signals_json": str(signals_path),
            "technical_signals_json": str(technical_path),
            "freshness_json": str(freshness_path),
        },
        output_dir=tmp_path / "out",
    )

    assert result["top5"] == []
    assert result["summary"]["zero_picks_reason"] == "missing current price"
    assert result["summary"]["pick_gate_top_reasons"]["missing current price"] == 1
    diagnostics = json.loads(Path(result["output_paths"]["sp500_pick_gate_diagnostics_json"]).read_text(encoding="utf-8"))
    assert diagnostics["diagnostic_count"] == 1
    assert diagnostics["diagnostics"][0]["recommended_fix"]


def test_relative_strength_mixed_label_for_split_windows():
    assert _relative_window_label(-3.0, 6.0, "peer group") == "Mixed, longer-term outperforming peer group"


def test_setup_quality_is_capped_for_watch_and_penalized():
    item = {
        "signal": "WATCH",
        "plan_geometry_status": "valid",
        "atr_check": "Realistic",
        "volume_confirmation": "Positive",
        "relative_strength": "Mixed, longer-term outperforming peer group",
        "relative_strength_source": "core50_sector_peer_median",
        "rr_from_current_price_to_target_2": 1.8,
        "price_freshness": "fresh",
        "plan_status": "Wait for Pullback",
        "event_risk_label": "Event data unavailable",
    }

    score, band, bullets = _setup_quality(item, {})

    assert score < 100
    assert score <= 90
    assert band in {"Good", "Excellent"}
    assert any("Watch signal caps" in bullet for bullet in bullets)


def _complete_plan(ticker: str, current_price: float) -> dict:
    entry_low = current_price - 2
    entry_high = current_price - 1
    entry_mid = (entry_low + entry_high) / 2
    return {
        "ticker": ticker,
        "company_name": f"{ticker} Corp",
        "signal": "BUY" if ticker == "T4" else "WATCH",
        "plan_status": "generated",
        "plan_geometry_status": "valid",
        "current_price": current_price,
        "price_date": "2026-06-01",
        "price_freshness": "fresh",
        "setup_type": "Pullback",
        "plan_actionability_label": "Wait for Pullback",
        "target_1": entry_mid + 5,
        "target_2": entry_mid + 9,
        "invalidation_level": entry_mid - 4,
        "ideal_entry_low": entry_low,
        "ideal_entry_high": entry_high,
        "ideal_entry_mid": entry_mid,
        "reward_risk_target_2": 2.1,
        "atr_check_label": "Realistic",
        "atr_check_score": 82,
        "volume_confirmation_label": "Positive",
        "volume_confirmation_score": 76,
        "relative_strength_label": "Outperforming",
        "relative_strength_score": 78,
        "entry_zone_rr_label": "Attractive",
        "current_price_rr_label": "Weak",
        "setup_quality_score": 82,
        "thesis_bullets": ["Complete local research plan."],
        "caution_bullets": ["Confirm latest price before use."],
        "next_check_bullets": ["Review risk context."],
    }


def _write_price_cache(path: Path, ticker: str, *, base: float) -> None:
    start = date(2026, 3, 1)
    history = []
    for index in range(90):
        close = base + index * 0.3
        history.append(
            {
                "date": (start + timedelta(days=index)).isoformat(),
                "open": close - 0.5,
                "high": close + 1.2,
                "low": close - 1.2,
                "close": close,
                "adjusted_close": close,
                "volume": 1_000_000 + (400_000 if index == 89 else 0),
            }
        )
    _write(path, {"data": {"ticker": ticker, "company_name": f"{ticker} Corp", "sector": "Information Technology", "price_history": history}})
