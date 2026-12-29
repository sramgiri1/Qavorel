import json
from datetime import date, timedelta
from pathlib import Path

from projects.alphahunter.nightly.core_watchlist.core_watchlist_builder import build_core_watchlist
from projects.alphahunter.nightly.core_watchlist.nightly_bootstrap import NightlyBootstrapError, bootstrap_sp500_nightly_inputs, missing_nightly_inputs
from projects.alphahunter.nightly.emerging_leaders.emerging_selector import select_emerging_leaders
from projects.alphahunter.nightly.emerging_leaders.emerging_universe import load_emerging_context
from core_watchlist_test_helpers import make_core_config, price_history


def test_core_watchlist_hard_gates_exclude_illiquid_and_short_history(tmp_path):
    fixture = make_core_config(tmp_path)
    cache_dir = Path(fixture["config"]["input_files"]["provider_cache_dir"])
    weak = {
        "provider": "yfinance",
        "ticker": "WEAK",
        "data": {
            "ticker": "WEAK",
            "company_name": "Weak Co",
            "sector": "Energy",
            "latest_price": 8.0,
            "market_cap": 1_000_000_000,
            "price_history": price_history(days=40, start=8.0, volume=10_000),
        },
    }
    (cache_dir / "yfinance_WEAK_all_1y.json").write_text(json.dumps(weak), encoding="utf-8")
    cache_path = Path(fixture["config"]["input_files"]["cached_sp500_constituents_json"])
    payload = json.loads(cache_path.read_text(encoding="utf-8"))
    payload["constituents"].append({"symbol": "WEAK", "name": "Weak Co", "sector": "Energy", "industry": "Oil"})
    cache_path.write_text(json.dumps(payload), encoding="utf-8")

    result = build_core_watchlist(fixture["config"])
    excluded = {row["ticker"]: row for row in result["excluded"]}
    assert "WEAK" in excluded
    reasons = set(excluded["WEAK"]["exclusion_reasons"])
    assert "price_below_minimum" in reasons
    assert "market_cap_below_minimum" in reasons
    assert "insufficient_price_history" in reasons
    assert all(row["ticker"] != "WEAK" for row in result["selected"])
    assert all(row["ticker"] != "WEAK" for row in result["records"])


def test_custom_watchlist_and_exclusions_restrict_core_selection(tmp_path):
    fixture = make_core_config(tmp_path)
    exclude = tmp_path / "manual_exclude.csv"
    persistent = tmp_path / "persistent_exclusions.csv"
    include = tmp_path / "manual_include.csv"
    exclude.write_text("ticker,reason,added_at,notes\nBBB,manual,2026-01-01,blocked\n", encoding="utf-8")
    persistent.write_text("ticker,reason,first_excluded_at,last_seen_at,exclusion_count,notes\nCCC,persist,2026-01-01,2026-01-02,1,blocked\n", encoding="utf-8")
    include.write_text("ticker,reason,added_at,notes\n", encoding="utf-8")
    fixture["config"]["input_files"]["manual_include_csv"] = str(include)
    fixture["config"]["input_files"]["manual_exclude_csv"] = str(exclude)
    fixture["config"]["input_files"]["persistent_exclusions_csv"] = str(persistent)
    fixture["config"]["watchlist"] = "AAA,BBB,CCC,DDD"
    result = build_core_watchlist(fixture["config"])
    selected = {row["ticker"] for row in result["records"]}
    excluded = {row["ticker"]: row["exclusion_reasons"] for row in result["excluded"]}
    assert "AAA" in selected
    assert "DDD" in selected
    assert "BBB" not in selected
    assert "CCC" not in selected
    assert "EEE" not in selected
    assert "manual_exclude" in excluded["BBB"]
    assert "persistent_exclusion" in excluded["CCC"]
    assert "outside_custom_watchlist" in excluded["EEE"]


def _write_price_cache(path: Path, ticker: str, *, price: float, volume: float, days: int = 80, market_cap: float = 2_000_000_000) -> None:
    first = date(2024, 1, 1)
    history = []
    for idx in range(days):
        close = price + idx * 0.05
        history.append(
            {
                "date": (first + timedelta(days=idx)).isoformat(),
                "open": close - 0.2,
                "high": close + 0.4,
                "low": close - 0.4,
                "close": close,
                "adjusted_close": close,
                "volume": volume,
            }
        )
    path.write_text(
        json.dumps(
            {
                "data": {
                    "ticker": ticker,
                    "company_name": f"{ticker} Corp",
                    "sector": "Information Technology",
                    "latest_price": price,
                    "market_cap": market_cap,
                    "price_history": history,
                }
            }
        ),
        encoding="utf-8",
    )


def test_emerging_market_universe_merges_broad_seed_names(tmp_path):
    core_path = tmp_path / "core.json"
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    seed = tmp_path / "universe_seed.csv"
    expanded = tmp_path / "expanded_universe_seed.csv"
    seed.write_text("ticker,name_optional\nGROW,Grow Co\n", encoding="utf-8")
    expanded.write_text("ticker,name_optional,source,notes\nTHIN,Thin Co,expanded_seed,illiquid\n", encoding="utf-8")
    _write_price_cache(cache_dir / "yfinance_AAA_all_1y.json", "AAA", price=40, volume=2_000_000)
    _write_price_cache(cache_dir / "yfinance_GROW_all_1y.json", "GROW", price=25, volume=2_000_000)
    _write_price_cache(cache_dir / "yfinance_THIN_all_1y.json", "THIN", price=4, volume=100, market_cap=50_000_000)
    core_path.write_text(
        json.dumps(
            {
                "records": [
                    {
                        "ticker": "AAA",
                        "company_name": "AAA Corp",
                        "sector": "Information Technology",
                        "sp500_member": True,
                        "latest_price": 40,
                        "market_cap": 20_000_000_000,
                        "core_watchlist_score": 80,
                        "source_paths": {"provider_cache": str(cache_dir / "yfinance_AAA_all_1y.json")},
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    config = {
        "input_files": {
            "core_watchlist_json": str(core_path),
            "provider_cache_dir": str(cache_dir),
            "universe_seed_csv": str(seed),
            "expanded_universe_seed_csv": str(expanded),
        },
        "universe": {
            "primary": "market",
            "include_existing_broad_universe": True,
            "minimum_price": 3,
            "minimum_market_cap": 500_000_000,
            "minimum_average_dollar_volume_20d": 10_000_000,
            "minimum_price_history_days": 60,
        },
        "selection": {"top_n": 5, "candidate_pool_size": 10, "max_candidate_pool_size": 10},
    }
    context = load_emerging_context(config, universe="market")
    tickers = {row["ticker"] for row in context["core_rows"]}
    assert "AAA" in tickers
    assert "GROW" in tickers
    assert "THIN" not in tickers
    assert context["universe_meta"]["broad_universe_merged"] is True
    assert context["universe_meta"]["broad_universe_added"] >= 1
    payload = select_emerging_leaders(config, top_n=5, universe="market")
    assert payload["summary"]["broad_universe_merged"] is True


def test_bootstrap_fails_fast_when_inputs_missing_and_unbuildable(tmp_path, monkeypatch):
    missing = {
        "core_watchlist": str(tmp_path / "missing_core.json"),
        "directional_signals": str(tmp_path / "missing_directional.json"),
        "technical_signals": str(tmp_path / "missing_technical.json"),
        "research_plans": str(tmp_path / "missing_plans.json"),
    }
    assert set(missing_nightly_inputs(missing)) == set(missing)

    def boom(*args, **kwargs):
        raise RuntimeError("no local cache")

    monkeypatch.setattr("projects.alphahunter.nightly.core_watchlist.nightly_bootstrap.run_core_watchlist", boom)
    monkeypatch.setattr("projects.alphahunter.nightly.core_watchlist.nightly_bootstrap.run_directional_signals", boom)
    monkeypatch.setattr("projects.alphahunter.nightly.core_watchlist.nightly_bootstrap.run_technical_indicators", boom)
    monkeypatch.setattr("projects.alphahunter.nightly.core_watchlist.nightly_bootstrap.run_research_plans", boom)
    try:
        bootstrap_sp500_nightly_inputs(paths=missing)
        raise AssertionError("expected bootstrap failure")
    except NightlyBootstrapError as exc:
        assert "provider cache" in str(exc).lower() or "missing" in str(exc).lower()
