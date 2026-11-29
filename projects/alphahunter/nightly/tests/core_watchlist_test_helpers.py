from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path


def price_history(days: int = 820, start: float = 100.0, volume: float = 5_000_000.0) -> list[dict]:
    first = date(2021, 1, 1)
    rows = []
    for idx in range(days):
        close = start + idx * 0.08
        rows.append(
            {
                "date": (first + timedelta(days=idx)).isoformat(),
                "open": close - 0.5,
                "high": close + 1.0,
                "low": close - 1.0,
                "close": close,
                "adjusted_close": close,
                "volume": volume + (idx % 7) * 1000,
            }
        )
    return rows


def make_core_config(tmp_path: Path, tickers: list[tuple[str, str, str]] | None = None) -> dict:
    tickers = tickers or [
        ("AAA", "AAA Corp", "Information Technology"),
        ("BBB", "BBB Corp", "Health Care"),
        ("CCC", "CCC Corp", "Financials"),
        ("DDD", "DDD Corp", "Industrials"),
        ("EEE", "EEE Corp", "Energy"),
        ("FFF", "FFF Corp", "Consumer Staples"),
    ]
    cache_dir = tmp_path / "provider_cache"
    output_dir = tmp_path / "core_watchlist"
    cache_dir.mkdir(parents=True)
    output_dir.mkdir(parents=True)
    constituents = []
    for index, (ticker, name, sector) in enumerate(tickers):
        constituents.append({"symbol": ticker, "name": name, "sector": sector, "industry": "Test Industry"})
        payload = {
            "provider": "yfinance",
            "ticker": ticker,
            "data": {
                "ticker": ticker,
                "company_name": name,
                "sector": sector,
                "industry": "Test Industry",
                "latest_price": 120 + index,
                "market_cap": 100_000_000_000 + index,
                "average_volume": 5_000_000 + index,
                "free_cash_flow_ttm": 1_000_000_000,
                "earnings_growth": 0.1,
                "revenue_growth": 0.08,
                "gross_margin": 0.5,
                "operating_margin": 0.25,
                "debt_to_equity": 0.5,
                "price_history": price_history(start=100 + index, volume=5_000_000 + index * 10_000),
            },
        }
        (cache_dir / f"yfinance_{ticker}_all_1y.json").write_text(json.dumps(payload), encoding="utf-8")
    constituent_cache = output_dir / "sp500_constituents_cache.json"
    constituent_cache.write_text(json.dumps({"constituents": constituents}), encoding="utf-8")
    technical_path = tmp_path / "technical_signals.json"
    technical_path.write_text(json.dumps({"signals": [{"ticker": tickers[0][0], "volume_signals": {"obv_rising": True, "cmf_positive": True, "volume_confirmed": True, "vwap_support": True}}]}), encoding="utf-8")
    config = {
        "enabled": True,
        "mode": "cache_first",
        "watchlist_name": "Core 50 S&P 500 Liquidity Watchlist",
        "target_count": min(4, len(tickers)),
        "constituent_source": {"fmp_stable_endpoint": "https://financialmodelingprep.com/stable/sp500-constituent", "allow_live_refresh": False},
        "input_files": {
            "cached_sp500_constituents_json": str(constituent_cache),
            "previous_core_watchlist_json": str(output_dir / "latest_core_watchlist.json"),
            "provider_cache_dir": str(cache_dir),
            "technical_signals_json": str(technical_path),
        },
        "output": {
            "core_watchlist_json": str(output_dir / "latest_core_watchlist.json"),
            "core_watchlist_csv": str(output_dir / "latest_core_watchlist.csv"),
            "core_watchlist_md": str(output_dir / "latest_core_watchlist.md"),
            "core_watchlist_summary_json": str(output_dir / "latest_core_watchlist_summary.json"),
            "core_watchlist_universe_txt": str(output_dir / "core_50_universe.txt"),
        },
        "eligibility": {
            "minimum_price_history_days": 756,
            "preferred_price_history_days": 1260,
            "minimum_median_dollar_volume_63d": 250_000_000,
            "minimum_median_dollar_volume_252d": 150_000_000,
            "minimum_average_daily_volume_63d": 1_500_000,
        },
        "scoring_weights": {"liquidity": 30, "track_record": 25, "quality": 20, "technical_volume_action": 15, "data_reliability": 10},
        "sector_balancing": {"enabled": True, "min_per_sector": 1, "max_per_sector": 2},
        "turnover_control": {"enabled": True, "max_additions_per_rebuild": 10, "max_removals_per_rebuild": 10, "manual_review_before_removal": True},
    }
    config_path = tmp_path / "core_config.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    return {"config": config, "config_path": config_path, "output_dir": output_dir}
