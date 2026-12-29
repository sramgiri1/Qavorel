import json
from datetime import date, timedelta
from pathlib import Path

from projects.alphahunter.automation.trading_calendar import is_trading_day, load_holidays
from projects.alphahunter.automation.automation_config import load_config
from projects.alphahunter.nightly.daily_bar_freshness import (
    computed_nyse_early_closes,
    computed_nyse_holidays,
    sanitize_price_history,
)
from projects.alphahunter.nightly.emerging_leaders.emerging_selector import select_emerging_leaders
from projects.alphahunter.nightly.providers.yfinance_provider import _same_session_quote
from projects.alphahunter.nightly.ranking import score_rank_key


OFFICIAL_HOLIDAYS = {
    2026: {
        "2026-01-01",
        "2026-01-19",
        "2026-02-16",
        "2026-04-03",
        "2026-05-25",
        "2026-06-19",
        "2026-07-03",
        "2026-09-07",
        "2026-11-26",
        "2026-12-25",
    },
    2027: {
        "2027-01-01",
        "2027-01-18",
        "2027-02-15",
        "2027-03-26",
        "2027-05-31",
        "2027-06-18",
        "2027-07-05",
        "2027-09-06",
        "2027-11-25",
        "2027-12-24",
    },
    2028: {
        "2028-01-17",
        "2028-02-21",
        "2028-04-14",
        "2028-05-29",
        "2028-06-19",
        "2028-07-04",
        "2028-09-04",
        "2028-11-23",
        "2028-12-25",
    },
}

OFFICIAL_EARLY_CLOSES = {
    2026: {"2026-11-27", "2026-12-24"},
    2027: {"2027-11-26"},
    2028: {"2028-07-03", "2028-11-24"},
}


def test_computed_nyse_holidays_match_official_2026_2028():
    for year, expected in OFFICIAL_HOLIDAYS.items():
        assert computed_nyse_holidays(year) == expected
        assert "2027-12-31" not in computed_nyse_holidays(year)
    holidays = set()
    for year in (2026, 2027, 2028):
        holidays.update(computed_nyse_holidays(year))
    file_holidays = load_holidays(load_config())
    assert holidays <= file_holidays
    trading, reason = is_trading_day(date(2027, 12, 31), load_config())
    assert trading is True
    assert reason is None
    closed, closed_reason = is_trading_day(date(2028, 1, 3), load_config())
    assert closed is True
    assert closed_reason is None


def test_computed_early_closes_match_official_2026_2028():
    for year, expected in OFFICIAL_EARLY_CLOSES.items():
        assert computed_nyse_early_closes(year) == expected


def test_same_session_quote_requires_verified_session_date():
    history = [{"date": "2026-12-28", "close": None, "high": 11.2, "low": 10.4}]

    class Fast:
        last_price = 10.8

    class Ticker:
        fast_info = Fast()

        def history(self, period="1d", interval="1m", auto_adjust=False):
            return None

    quote, quote_date, _adjusted = _same_session_quote(Ticker(), history)
    assert quote is None
    assert quote_date is None

    class DatedFast:
        last_price = 10.8
        last_trade_time = "2026-12-28T15:59:00-05:00"

    class DatedTicker:
        fast_info = DatedFast()

        def history(self, period="1d", interval="1m", auto_adjust=False):
            raise AssertionError("dated fast_info should not need intraday fallback")

    quote, quote_date, _adjusted = _same_session_quote(DatedTicker(), history)
    assert quote == 10.8
    assert quote_date == "2026-12-28"


def test_quote_fill_rejects_mismatched_session_even_inside_range():
    repaired = sanitize_price_history(
        [
            {"date": "2026-12-24", "open": 10, "high": 11, "low": 9, "close": 10.5, "volume": 1000},
            {"date": "2026-12-28", "open": 10.6, "high": 11.2, "low": 10.4, "close": None, "volume": 1100},
        ],
        session_quote=10.8,
        session_quote_date="2026-12-29",
    )
    assert repaired[-1]["date"] == "2026-12-24"


def _write_history(path: Path, ticker: str, *, price: float, drift: float = 0.08) -> None:
    first = date(2024, 1, 1)
    history = []
    for idx in range(90):
        close = price + idx * drift
        history.append(
            {
                "date": (first + timedelta(days=idx)).isoformat(),
                "open": close - 0.2,
                "high": close + 0.5,
                "low": close - 0.4,
                "close": close,
                "adjusted_close": close,
                "volume": 2_500_000,
            }
        )
    path.write_text(
        json.dumps(
            {
                "data": {
                    "ticker": ticker,
                    "company_name": f"{ticker} Corp",
                    "sector": "Information Technology",
                    "latest_price": history[-1]["close"],
                    "market_cap": 2_000_000_000,
                    "price_history": history,
                }
            }
        ),
        encoding="utf-8",
    )


def test_emerging_market_universe_prefers_non_sp500(tmp_path):
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    core_path = tmp_path / "core.json"
    rows = []
    for index, ticker in enumerate(["MEGA1", "MEGA2", "MEGA3", "MEGA4", "MEGA5", "MEGA6"]):
        cache_path = cache_dir / f"{ticker}.json"
        _write_history(cache_path, ticker, price=80 + index)
        rows.append(
            {
                "ticker": ticker,
                "company_name": f"{ticker} Corp",
                "sector": "Information Technology" if index < 3 else "Industrials",
                "sp500_member": True,
                "latest_price": 80 + index,
                "market_cap": 80_000_000_000,
                "core_watchlist_score": 95 - index,
                "emerging_rank_score": 95 - index,
                "quality_score": 80,
                "data_reliability_score": 90,
                "source_paths": {"provider_cache": str(cache_path)},
            }
        )
    seed = tmp_path / "seed.csv"
    expanded = tmp_path / "expanded.csv"
    seed.write_text("ticker,name_optional\nGROW1,Grow 1\nGROW2,Grow 2\nGROW3,Grow 3\nGROW4,Grow 4\nGROW5,Grow 5\nGROW6,Grow 6\n", encoding="utf-8")
    expanded.write_text("ticker,name_optional\n", encoding="utf-8")
    for index, ticker in enumerate(["GROW1", "GROW2", "GROW3", "GROW4", "GROW5", "GROW6"]):
        _write_history(cache_dir / f"yfinance_{ticker}_all_1y.json", ticker, price=20 + index, drift=0.12)
    core_path.write_text(json.dumps({"records": rows, "selected": rows}), encoding="utf-8")
    config = {
        "input_files": {
            "core_watchlist_json": str(core_path),
            "provider_cache_dir": str(cache_dir),
            "universe_seed_csv": str(seed),
            "expanded_universe_seed_csv": str(expanded),
        },
        "universe": {
            "primary": "market",
            "include_sp500": False,
            "include_existing_broad_universe": True,
            "minimum_price": 3,
            "minimum_market_cap": 500_000_000,
            "minimum_average_dollar_volume_20d": 10_000_000,
            "minimum_price_history_days": 60,
        },
        "selection": {"top_n": 5, "candidate_pool_size": 20, "max_candidate_pool_size": 20},
    }
    payload = select_emerging_leaders(config, top_n=5, universe="market")
    selected = [item["ticker"] for item in payload["emerging_leaders"]]
    assert selected
    assert all(ticker.startswith("GROW") for ticker in selected)
    assert payload["summary"]["emerging_selected_tickers"] == selected


def test_sp500_seed_names_are_not_relabelled_as_non_sp500(tmp_path):
    from projects.alphahunter.nightly.emerging_leaders.emerging_universe import load_emerging_context

    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    core_path = tmp_path / "core.json"
    seed = tmp_path / "seed.csv"
    expanded = tmp_path / "expanded.csv"
    constituents = tmp_path / "sp500.json"
    seed.write_text("ticker,name_optional\nNVDA,NVIDIA\nGROW,Grow Co\n", encoding="utf-8")
    expanded.write_text("ticker,name_optional\n", encoding="utf-8")
    constituents.write_text(json.dumps({"constituents": [{"symbol": "NVDA", "name": "NVIDIA", "sector": "Information Technology", "industry": "Semiconductors"}]}), encoding="utf-8")
    _write_history(cache_dir / "yfinance_NVDA_all_1y.json", "NVDA", price=40)
    _write_history(cache_dir / "yfinance_GROW_all_1y.json", "GROW", price=22)
    core_path.write_text(json.dumps({"records": []}), encoding="utf-8")
    context = load_emerging_context(
        {
            "input_files": {
                "core_watchlist_json": str(core_path),
                "provider_cache_dir": str(cache_dir),
                "universe_seed_csv": str(seed),
                "expanded_universe_seed_csv": str(expanded),
                "cached_sp500_constituents_json": str(constituents),
            },
            "universe": {"primary": "market", "include_existing_broad_universe": True, "minimum_price": 3, "minimum_market_cap": 500_000_000, "minimum_average_dollar_volume_20d": 10_000_000, "minimum_price_history_days": 60},
        },
        universe="market",
    )
    by_ticker = {row["ticker"]: row for row in context["core_rows"]}
    assert by_ticker["NVDA"]["sp500_member"] is True
    assert by_ticker["GROW"]["sp500_member"] is False


def test_identical_rank_inputs_are_deterministic_regardless_of_input_order():
    rows = [
        {"ticker": "BBB", "score": 80.001},
        {"ticker": "AAA", "score": 80.004},
        {"ticker": "CCC", "score": 79.2},
    ]
    first = sorted(rows, key=lambda row: score_rank_key(row["score"], row["ticker"]))
    second = sorted(reversed(rows), key=lambda row: score_rank_key(row["score"], row["ticker"]))
    assert [row["ticker"] for row in first] == [row["ticker"] for row in second] == ["AAA", "BBB", "CCC"]
