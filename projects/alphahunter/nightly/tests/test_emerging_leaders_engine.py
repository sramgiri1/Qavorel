import json
from datetime import date, timedelta
from pathlib import Path

from projects.alphahunter.nightly.emerging_leaders.emerging_renderer import write_emerging_outputs
from projects.alphahunter.nightly.emerging_leaders.emerging_selector import select_emerging_leaders
from projects.alphahunter.nightly.emerging_leaders.pre_breakout_levels import build_pre_breakout_levels
from projects.alphahunter.nightly.emerging_leaders.base_formation import analyze_base_formation
from projects.alphahunter.nightly.emerging_leaders.emerging_quality import build_emerging_quality
from projects.alphahunter.nightly.emerging_leaders.theme_strength import map_theme


def test_emerging_selector_returns_complete_candidates_without_provider_calls(tmp_path):
    core_path = tmp_path / "core.json"
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    rows = []
    for index in range(7):
        ticker = f"E{index}"
        cache_path = cache_dir / f"{ticker}.json"
        _write_price_cache(cache_path, ticker, base=40 + index * 4)
        rows.append(
            {
                "ticker": ticker,
                "company_name": f"{ticker} Corp",
                "sector": "Information Technology" if index < 4 else "Industrials",
                "industry": "Cloud Software",
                "sp500_member": True,
                "latest_price": 40 + index * 4,
                "market_cap": 2_000_000_000,
                "core_watchlist_score": 80 - index,
                "quality_score": 72,
                "data_reliability_score": 85,
                "source_paths": {"provider_cache": str(cache_path)},
            }
        )
    core_path.write_text(json.dumps({"records": rows}), encoding="utf-8")
    config = {
        "input_files": {"core_watchlist_json": str(core_path)},
        "selection": {"top_n": 5, "candidate_pool_size": 5, "max_candidate_pool_size": 7},
        "universe": {"minimum_price": 3, "minimum_market_cap": 500_000_000, "include_existing_broad_universe": False, "primary": "core50"},
    }

    payload = select_emerging_leaders(config, top_n=5)

    assert payload["provider_calls_made"] == 0
    assert payload["fmp_calls_made"] == 0
    assert payload["summary"]["emerging_complete_count"] == 5
    assert len(payload["emerging_leaders"]) == 5
    first = payload["emerging_leaders"][0]
    for key in ("breakout_level", "entry_zone", "trigger_price", "target_1", "target_2", "invalidation_level", "reward_risk", "time_horizon", "activation_trigger", "review_signals"):
        assert first.get(key) not in (None, "", "n/a", [])


def test_pre_breakout_levels_generate_required_plan_fields(tmp_path):
    cache_path = tmp_path / "E0.json"
    _write_price_cache(cache_path, "E0", base=50)
    history = json.loads(cache_path.read_text(encoding="utf-8"))["data"]["price_history"]
    base = analyze_base_formation(history)

    levels = build_pre_breakout_levels(history, base)

    assert levels["breakout_level"] > levels["current_price"]
    assert levels["ideal_entry_low"] <= levels["ideal_entry_mid"] <= levels["ideal_entry_high"]
    assert levels["target_2"] > levels["target_1"]
    assert levels["invalidation_level"] < levels["ideal_entry_low"]
    assert levels["reward_risk_from_entry"] > 0
    assert levels["activation_trigger"]
    assert levels["review_signals"]
    assert levels["atr_check"] != "Target Too Stretched"
    assert levels["target_2_distance_atr"] <= 5.0


def test_theme_mapping_overrides_for_called_out_tickers():
    assert map_theme({"ticker": "BWA", "company_name": "BorgWarner Inc.", "sector": "Consumer Discretionary"}) == "Auto Components / Mobility"
    assert map_theme({"ticker": "SMCI", "company_name": "Super Micro Computer", "sector": "Information Technology"}) == "AI Infrastructure / Datacenter Hardware"
    assert map_theme({"ticker": "FSLR", "company_name": "First Solar", "sector": "Information Technology"}) == "Solar / Clean Energy"


def test_emerging_renderer_writes_html_json_summary_and_quality(tmp_path):
    payload = {
        "generated_at": "2026-06-01T12:00:00Z",
        "top_n_requested": 1,
        "summary": {"top_n_requested": 1, "emerging_complete_count": 1},
        "emerging_leaders": [
            {
                "rank": 1,
                "ticker": "E0",
                "company_name": "Emerging Corp",
                "sector": "Information Technology",
                "theme": "Cloud Software",
                "pre_breakout_stage": "Near breakout",
                "setup_type": "Pre-Breakout Base",
                "completion_status": "complete",
                "current_price": 50,
                "breakout_level": 53,
                "distance_to_breakout_pct": 6,
                "entry_zone": "$53.10 - $54.00",
                "trigger_price": 53.1,
                "target_1": 58,
                "target_2": 63,
                "invalidation_level": 48,
                "reward_risk": "2.00R",
                "time_horizon": "5-21 trading days",
                "activation_trigger": "Close above $53.00.",
                "activation_trigger_bullets": ["Close above breakout."],
                "review_signals": ["Reassess near Target 1."],
                "atr_check": "Realistic",
                "volume_confirmation": "Positive",
                "relative_strength": "Outperforming",
                "accumulation_label": "Positive accumulation",
                "thesis_bullets": ["Base quality is strong."],
                "why_emerging_bullets": ["Relative strength is improving."],
                "caution_bullets": ["Setup has not triggered yet."],
                "next_check_bullets": ["Watch breakout volume."],
            }
        ],
        "diagnostics": [],
    }

    paths = write_emerging_outputs(payload, {"output": {"output_dir": str(tmp_path), "history_dir": str(tmp_path / "history")}})

    assert Path(paths["emerging_leaders_json"]).exists()
    assert Path(paths["emerging_leaders_html"]).exists()
    assert Path(paths["emerging_leaders_summary_json"]).exists()
    assert Path(paths["emerging_quality_html"]).exists()
    assert "Qavorel Emerging Leaders" in Path(paths["emerging_leaders_html"]).read_text(encoding="utf-8")


def test_emerging_quality_fails_incomplete_full_card():
    payload = {"top_n_requested": 1, "emerging_leaders": [{"ticker": "BAD", "completion_status": "complete", "current_price": 10}]}

    quality = build_emerging_quality(payload)

    assert quality["status"] == "failed"
    assert any("missing required emerging card field" in error for error in quality["errors"])


def _write_price_cache(path: Path, ticker: str, *, base: float) -> None:
    start = date(2026, 2, 1)
    history = []
    for index in range(90):
        drift = min(index, 55) * 0.08
        close = base + drift
        if index >= 55:
            close = base + 4.3 + ((index % 7) - 3) * 0.08
        high = close + (1.8 if index == 70 else 0.55)
        low = close - 0.55
        history.append(
            {
                "date": (start + timedelta(days=index)).isoformat(),
                "open": close - 0.15,
                "high": high,
                "low": low,
                "close": close,
                "adjusted_close": close,
                "volume": 1_000_000 + (100_000 if index % 4 == 0 else 0),
            }
        )
    path.write_text(json.dumps({"data": {"ticker": ticker, "company_name": f"{ticker} Corp", "sector": "Information Technology", "price_history": history}}), encoding="utf-8")
