import json
from datetime import date, timedelta
from pathlib import Path

from projects.alphahunter.nightly.sp500_movers.sp500_movers_engine import build_sp500_movers
from projects.alphahunter.nightly.sp500_movers.sp500_movers_renderer import write_sp500_movers_outputs


def test_sp500_movers_engine_selects_top_five_without_provider_calls(tmp_path):
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    selected = []
    for index in range(7):
        ticker = f"T{index}"
        cache_path = cache_dir / f"{ticker}.json"
        _write_price_cache(cache_path, ticker, base=100 + index * 10, final_jump=1 + index)
        selected.append(
            {
                "ticker": ticker,
                "company_name": f"{ticker} Corp",
                "sector": "Information Technology" if index < 4 else "Industrials",
                "selected": True,
                "source_paths": {"provider_cache": str(cache_path)},
            }
        )
    core_path = tmp_path / "core_watchlist.json"
    core_path.write_text(json.dumps({"selected": selected}), encoding="utf-8")

    payload = build_sp500_movers({"core_watchlist_json": str(core_path)}, count=5)

    assert payload["provider_calls_made"] == 0
    assert payload["fmp_calls_made"] == 0
    assert payload["summary"]["movers_selected"] == 5
    assert len(payload["movers"]) == 5
    assert payload["movers"][0]["rank"] == 1
    assert payload["movers"][0]["mover_score"] >= payload["movers"][-1]["mover_score"]


def test_downside_mover_levels_are_direction_aware(tmp_path):
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    cache_path = cache_dir / "COST.json"
    _write_price_cache(cache_path, "COST", base=900, final_jump=-25)
    core_path = tmp_path / "core_watchlist.json"
    core_path.write_text(
        json.dumps({"selected": [{"ticker": "COST", "company_name": "Costco", "sector": "Consumer Staples", "selected": True, "source_paths": {"provider_cache": str(cache_path)}}]}),
        encoding="utf-8",
    )

    payload = build_sp500_movers({"core_watchlist_json": str(core_path)}, count=1)

    mover = payload["movers"][0]
    assert mover["percent_change_1d"] < 0
    assert mover["follow_through_watch_level"] <= mover["current_price"]
    assert mover["fade_watch_level"] >= mover["current_price"]


def test_sp500_movers_renderer_writes_html_json_and_summary(tmp_path):
    payload = {
        "generated_at": "2026-06-01T12:00:00Z",
        "mode": "sp500_top_movers",
        "summary": {"movers_selected": 1, "provider_calls_made": 0, "fmp_calls_made": 0},
        "movers": [
            {
                "rank": 1,
                "ticker": "MSFT",
                "company_name": "Microsoft",
                "sector": "Information Technology",
                "current_price": 450,
                "percent_change_1d": 4.2,
                "relative_volume": 2.1,
                "atr_move": 1.4,
                "volume_confirmation": "Strong",
                "mover_type": "Upside Volume Breakout",
                "move_reason": "Price moved sharply with above-normal participation.",
            }
        ],
        "warnings": [],
        "errors": [],
    }

    paths = write_sp500_movers_outputs(payload, output_dir=tmp_path)

    assert Path(paths["sp500_movers_json"]).exists()
    assert Path(paths["sp500_movers_html"]).exists()
    assert Path(paths["sp500_movers_summary_json"]).exists()
    assert "S&P 500 Top Movers" in Path(paths["sp500_movers_html"]).read_text(encoding="utf-8")


def _write_price_cache(path: Path, ticker: str, *, base: float, final_jump: float) -> None:
    start = date(2026, 4, 1)
    history = []
    for index in range(25):
        close = base + index * 0.2
        if index == 24:
            close += final_jump
        history.append(
            {
                "date": (start + timedelta(days=index)).isoformat(),
                "open": close - 0.4,
                "high": close + 1.0,
                "low": close - 1.0,
                "close": close,
                "adjusted_close": close,
                "volume": 1_000_000 + index * 10_000 + (500_000 if index == 24 else 0),
            }
        )
    path.write_text(json.dumps({"data": {"company_name": f"{ticker} Corp", "sector": "Information Technology", "price_history": history}}), encoding="utf-8")
