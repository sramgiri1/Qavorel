import json
from datetime import date, timedelta
from pathlib import Path

from projects.alphahunter.nightly.core_watchlist.core_watchlist_builder import build_core_watchlist
from projects.alphahunter.nightly.core_watchlist.nightly_bootstrap import NightlyBootstrapError, bootstrap_sp500_nightly_inputs, missing_nightly_inputs
from projects.alphahunter.nightly.core_watchlist.provider_cache_loader import load_provider_cache
from projects.alphahunter.nightly.core_watchlist.provider_refresh import refresh_universe_provider_data
from projects.alphahunter.nightly.emerging_leaders.emerging_selector import select_emerging_leaders
from projects.alphahunter.nightly.emerging_leaders.emerging_universe import load_emerging_context
from projects.alphahunter.nightly.run import main as nightly_main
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
    monkeypatch.setattr("projects.alphahunter.nightly.core_watchlist.nightly_bootstrap.refresh_universe_provider_data", boom)
    try:
        bootstrap_sp500_nightly_inputs(paths=missing, provider_mode="cache-only")
        raise AssertionError("expected bootstrap failure")
    except NightlyBootstrapError as exc:
        assert "provider cache" in str(exc).lower() or "missing" in str(exc).lower()


def test_cache_loader_prefers_file_with_price_history_and_market_cap(tmp_path):
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    (cache_dir / "etrade_AAA_quote.json").write_text(json.dumps({"data": {"ticker": "AAA", "latest_price": 10}}), encoding="utf-8")
    (cache_dir / "yfinance_AAA_all_5y.json").write_text(
        json.dumps({"data": {"ticker": "AAA", "latest_price": 120, "market_cap": 20_000_000_000, "price_history": price_history()}}),
        encoding="utf-8",
    )
    data, path = load_provider_cache("AAA", cache_dir)
    assert data["market_cap"] == 20_000_000_000
    assert len(data["price_history"]) >= 756
    assert path.endswith("yfinance_AAA_all_5y.json")


def test_missing_market_cap_does_not_wipe_core_universe(tmp_path):
    fixture = make_core_config(tmp_path)
    cache_dir = Path(fixture["config"]["input_files"]["provider_cache_dir"])
    payload = json.loads((cache_dir / "yfinance_AAA_all_1y.json").read_text(encoding="utf-8"))
    payload["data"].pop("market_cap", None)
    (cache_dir / "yfinance_AAA_all_1y.json").write_text(json.dumps(payload), encoding="utf-8")
    result = build_core_watchlist(fixture["config"])
    aaa = next(row for row in result["records"] if row["ticker"] == "AAA")
    assert aaa["eligible"] is True
    assert "market_cap_unavailable" in aaa["warnings"]


def test_non_sp500_watchlist_and_manual_include_use_emerging_gates(tmp_path):
    fixture = make_core_config(tmp_path)
    cache_dir = Path(fixture["config"]["input_files"]["provider_cache_dir"])
    grow = {
        "data": {
            "ticker": "GROW",
            "company_name": "Grow Co",
            "sector": "Information Technology",
            "latest_price": 25.0,
            "market_cap": 800_000_000,
            "price_history": price_history(days=80, start=25.0, volume=2_000_000),
        }
    }
    (cache_dir / "yfinance_GROW_all_1y.json").write_text(json.dumps(grow), encoding="utf-8")
    include = tmp_path / "manual_include.csv"
    include.write_text("ticker,reason,added_at,notes\nGROW,manual,2026-01-01,user include\n", encoding="utf-8")
    fixture["config"]["input_files"]["manual_include_csv"] = str(include)
    fixture["config"]["watchlist"] = "AAA,GROW"
    result = build_core_watchlist(fixture["config"])
    tickers = {row["ticker"] for row in result["records"]}
    assert "GROW" in tickers
    assert "AAA" in tickers


def test_bootstrap_cli_flags_exist():
    import argparse
    from projects.alphahunter.nightly.run import main as _unused
    from projects.alphahunter.nightly import run as nightly_run
    parser = argparse.ArgumentParser()
    # Flags named in the bootstrap hint must exist on the nightly CLI.
    try:
        nightly_main(["--help"])
    except SystemExit as exc:
        assert exc.code == 0
    source = Path(nightly_run.__file__).read_text(encoding="utf-8")
    for flag in ("--nightly-sp500", "--core-watchlist", "--directional-signals", "--technical-indicators", "--research-plans", "--refresh-sp500-constituents"):
        assert flag in source


def test_fresh_checkout_bootstrap_fetches_provider_data_and_builds_universe(tmp_path, monkeypatch):
    cache_dir = tmp_path / "provider_cache"
    cache_dir.mkdir()
    core_out = tmp_path / "core"
    core_out.mkdir()
    seed = tmp_path / "seed.csv"
    expanded = tmp_path / "expanded.csv"
    seed.write_text("ticker,name_optional\nGROW,Grow Co\n", encoding="utf-8")
    expanded.write_text("ticker,name_optional,source,notes\n", encoding="utf-8")
    constituents = tmp_path / "sp500.json"
    constituents.write_text(json.dumps({"constituents": [{"symbol": "AAA", "name": "AAA Corp", "sector": "Information Technology"}]}), encoding="utf-8")
    config = {
        "input_files": {
            "cached_sp500_constituents_json": str(constituents),
            "provider_cache_dir": str(cache_dir),
            "universe_seed_csv": str(seed),
            "expanded_universe_seed_csv": str(expanded),
            "previous_core_watchlist_json": str(core_out / "latest_core_watchlist.json"),
            "technical_signals_json": str(tmp_path / "technical.json"),
        },
        "output": {
            "core_watchlist_json": str(core_out / "latest_core_watchlist.json"),
            "core_watchlist_csv": str(core_out / "latest_core_watchlist.csv"),
            "core_watchlist_md": str(core_out / "latest_core_watchlist.md"),
            "core_watchlist_summary_json": str(core_out / "latest_core_watchlist_summary.json"),
            "core_watchlist_universe_txt": str(core_out / "core_50_universe.txt"),
        },
        "eligibility": {"minimum_price_history_days": 756, "minimum_median_dollar_volume_63d": 1, "minimum_median_dollar_volume_252d": 1, "minimum_average_daily_volume_63d": 1, "minimum_price": 1, "minimum_market_cap": 1},
        "target_count": 1,
        "sector_balancing": {"enabled": False},
        "turnover_control": {"enabled": False},
    }
    config_path = tmp_path / "core_config.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    fetched = []

    class FakeTicker:
        def __init__(self, ticker):
            self.ticker = ticker
        def to_dict(self):
            history = price_history(days=800, start=40.0 if self.ticker == "GROW" else 120.0, volume=5_000_000)
            return {
                "ticker": self.ticker,
                "company_name": f"{self.ticker} Corp",
                "sector": "Information Technology",
                "latest_price": history[-1]["close"],
                "market_cap": 20_000_000_000 if self.ticker == "AAA" else 800_000_000,
                "price_history": history,
                "primary_provider": "mock",
            }

    def fake_fetch(ticker, period="5y"):
        fetched.append((ticker, period))
        return FakeTicker(ticker)

    paths = {
        "core_watchlist": str(core_out / "latest_core_watchlist.json"),
        "directional_signals": str(tmp_path / "directional.json"),
        "technical_signals": str(tmp_path / "technical.json"),
        "research_plans": str(tmp_path / "plans.json"),
    }

    def write_stub(path_key):
        def _inner(*args, **kwargs):
            Path(paths[path_key]).write_text(json.dumps({"generated_at": "2099-01-01T00:00:00Z", "signals": [], "cards": [], "composites": []}), encoding="utf-8")
            return {"output_paths": {}}
        return _inner

    monkeypatch.setattr("projects.alphahunter.nightly.core_watchlist.nightly_bootstrap.run_directional_signals", write_stub("directional_signals"))
    monkeypatch.setattr("projects.alphahunter.nightly.core_watchlist.nightly_bootstrap.run_technical_indicators", write_stub("technical_signals"))
    monkeypatch.setattr("projects.alphahunter.nightly.core_watchlist.nightly_bootstrap.run_research_plans", write_stub("research_plans"))
    monkeypatch.setattr("projects.alphahunter.nightly.core_watchlist.core_watchlist_integration.load_core_watchlist_config", lambda path=None: config)
    monkeypatch.setattr("projects.alphahunter.nightly.core_watchlist.nightly_bootstrap.load_core_watchlist_config", lambda path=None: config)
    monkeypatch.setattr("projects.alphahunter.nightly.core_watchlist.provider_refresh.load_sp500_constituents", lambda cfg: ([type("C", (), {"ticker": "AAA"})()], {}))
    monkeypatch.setattr("projects.alphahunter.nightly.core_watchlist.provider_refresh._load_seed_rows", lambda inputs, cfg: [{"ticker": "GROW", "company_name": "Grow Co"}])

    result = bootstrap_sp500_nightly_inputs(
        core_config_path=config_path,
        paths=paths,
        provider_mode="live",
        fetch_ticker=fake_fetch,
        force=True,
    )
    assert fetched
    assert all(period == "5y" for _ticker, period in fetched)
    core = json.loads(Path(paths["core_watchlist"]).read_text(encoding="utf-8"))
    assert core["summary"]["selected_count"] >= 1
    context = load_emerging_context(
        {
            "input_files": {
                "core_watchlist_json": paths["core_watchlist"],
                "provider_cache_dir": str(cache_dir),
                "universe_seed_csv": str(seed),
                "expanded_universe_seed_csv": str(expanded),
            },
            "universe": {"primary": "market", "include_existing_broad_universe": True, "minimum_price": 3, "minimum_market_cap": 1, "minimum_average_dollar_volume_20d": 1, "minimum_price_history_days": 60},
        },
        universe="market",
    )
    tickers = {row["ticker"] for row in context["core_rows"]}
    assert "AAA" in tickers
    assert "GROW" in tickers
    grow = next(row for row in context["core_rows"] if row["ticker"] == "GROW")
    assert grow["emerging_rank_score"] != 50.0
    assert result["provider_refresh"]["fetched"] >= 1
    assert result["provider_refresh"]["coverage"] >= 0.7


def test_refresh_expires_cache_and_keeps_stale_file_on_failure(tmp_path):
    from projects.alphahunter.nightly.core_watchlist.provider_cache_loader import write_canonical_provider_cache
    from projects.alphahunter.nightly.core_watchlist.provider_refresh import refresh_universe_provider_data

    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    history = price_history()
    write_canonical_provider_cache("AAA", {"ticker": "AAA", "latest_price": 120, "market_cap": 2e10, "price_history": history, "primary_provider": "mock"}, cache_dir)
    path = cache_dir / "canonical_AAA_all.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["session_date"] = "2020-01-01"
    payload["cached_at"] = "2020-01-01T00:00:00Z"
    path.write_text(json.dumps(payload), encoding="utf-8")
    fetched = []

    def fake_fetch(ticker, period="5y"):
        fetched.append(ticker)
        raise RuntimeError("provider down")

    result = refresh_universe_provider_data(
        {"input_files": {"provider_cache_dir": str(cache_dir)}},
        tickers=["AAA"],
        fetch_ticker=fake_fetch,
        cache_dir=str(cache_dir),
        coverage_fail=0.0,
        max_workers=1,
    )
    assert fetched == ["AAA"]
    kept = json.loads(path.read_text(encoding="utf-8"))
    assert kept["stale"] is True
    data, _ = load_provider_cache("AAA", cache_dir)
    assert data["stale"] is True
    assert result["stale_kept"] == ["AAA"]


def test_fresh_canonical_cache_is_reused_within_session(tmp_path):
    from projects.alphahunter.nightly.core_watchlist.provider_cache_loader import write_canonical_provider_cache
    from projects.alphahunter.nightly.core_watchlist.provider_refresh import refresh_universe_provider_data

    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    write_canonical_provider_cache("AAA", {"ticker": "AAA", "latest_price": 120, "market_cap": 2e10, "price_history": price_history(), "primary_provider": "mock"}, cache_dir)
    fetched = []

    def fake_fetch(ticker, period="5y"):
        fetched.append(ticker)
        raise AssertionError("should not refetch fresh cache")

    result = refresh_universe_provider_data(
        {"input_files": {"provider_cache_dir": str(cache_dir)}},
        tickers=["AAA"],
        fetch_ticker=fake_fetch,
        cache_dir=str(cache_dir),
        max_workers=1,
    )
    assert fetched == []
    assert result["cache_hits"] == 1
    assert result["coverage"] == 1.0


def test_watchlist_refresh_fetches_only_requested_tickers(tmp_path, monkeypatch):
    from projects.alphahunter.nightly.core_watchlist.provider_refresh import collect_refresh_tickers

    monkeypatch.setattr(
        "projects.alphahunter.nightly.core_watchlist.provider_refresh.load_sp500_constituents",
        lambda cfg: ([type("C", (), {"ticker": "AAA"})(), type("C", (), {"ticker": "BBB"})()], {}),
    )
    monkeypatch.setattr(
        "projects.alphahunter.nightly.core_watchlist.provider_refresh._load_seed_rows",
        lambda inputs, cfg: [{"ticker": "GROW"}],
    )
    tickers = collect_refresh_tickers({"watchlist": "MSFT,GROW"})
    assert tickers == ["MSFT", "GROW"]


def test_analysis_universe_does_not_overwrite_top_25(tmp_path, monkeypatch):
    from projects.alphahunter.nightly.core_watchlist.analysis_universe import write_analysis_universe

    top25 = tmp_path / "top_25.json"
    report = tmp_path / "latest_report.json"
    top25.write_text(json.dumps([{"ticker": "KEEP"}]), encoding="utf-8")
    report.write_text(json.dumps({"top_25": [{"ticker": "KEEP"}]}), encoding="utf-8")
    write_analysis_universe(
        [{"ticker": "AAA", "company_name": "AAA"}, {"ticker": "GROW", "sp500_member": False, "emerging_rank_score": 70}],
        path=tmp_path / "analysis.json",
    )
    assert json.loads(top25.read_text(encoding="utf-8")) == [{"ticker": "KEEP"}]
    assert json.loads(report.read_text(encoding="utf-8"))["top_25"] == [{"ticker": "KEEP"}]
    analysis = json.loads((tmp_path / "analysis.json").read_text(encoding="utf-8"))
    assert {row["ticker"] for row in analysis["candidates"]} == {"AAA", "GROW"}


def test_low_refresh_coverage_fails_closed(tmp_path):
    from projects.alphahunter.nightly.core_watchlist.provider_refresh import refresh_universe_provider_data

    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()

    def fake_fetch(ticker, period="5y"):
        raise RuntimeError("no data")

    result = refresh_universe_provider_data(
        {"input_files": {"provider_cache_dir": str(cache_dir)}},
        tickers=["AAA", "BBB", "CCC"],
        fetch_ticker=fake_fetch,
        cache_dir=str(cache_dir),
        max_workers=1,
    )
    assert result["coverage_status"] == "failed"
    assert result["coverage"] == 0.0


def test_missing_broker_config_falls_through_to_yfinance(monkeypatch):
    from projects.alphahunter.broker.etrade.etrade_config import MissingBrokerConfigError
    from projects.alphahunter.nightly.providers.etrade_quote_provider import ETradeQuoteProvider
    from projects.alphahunter.providers.etrade_market_data_provider import ETradeMarketDataProvider

    def boom(*args, **kwargs):
        raise MissingBrokerConfigError("missing etrade_config.json")

    monkeypatch.setattr("projects.alphahunter.providers.etrade_market_data_provider.load_etrade_config", boom)
    adapter = ETradeMarketDataProvider({})
    assert adapter.is_available is False
    provider = ETradeQuoteProvider({"enabled": True}, {})
    assert provider.is_available is False


def test_research_plans_include_merged_emerging_name(tmp_path):
    from projects.alphahunter.nightly.core_watchlist.analysis_universe import write_analysis_universe
    from projects.alphahunter.nightly.directional_signals.signal_engine import DirectionalSignalEngine
    from projects.alphahunter.nightly.research_plans.research_plan_builder import build_research_plans
    from projects.alphahunter.nightly.technical_indicators.indicator_builder import build_technical_indicators

    cache_dir = tmp_path / "provider_cache"
    cache_dir.mkdir()
    history = price_history(days=200, start=40.0, volume=3_000_000)
    from datetime import date, timedelta
    from projects.alphahunter.nightly.daily_bar_freshness import latest_completed_session
    last_session = latest_completed_session()
    recent_start = last_session - timedelta(days=199)
    for idx, row in enumerate(history):
        row["date"] = (recent_start + timedelta(days=idx)).isoformat()
    for ticker in ("AAA", "GROW"):
        (cache_dir / f"canonical_{ticker}_all.json").write_text(
            json.dumps({"cached_at": "2099-01-01T00:00:00Z", "session_date": "2099-01-01", "data": {"ticker": ticker, "latest_price": history[-1]["close"], "market_cap": 2e10, "price_history": history}}),
            encoding="utf-8",
        )
    analysis = tmp_path / "analysis.json"
    write_analysis_universe(
        [
            {"ticker": "AAA", "company_name": "AAA Corp", "sp500_member": True, "core_watchlist_score": 80, "latest_price": history[-1]["close"]},
            {"ticker": "GROW", "company_name": "Grow Co", "sp500_member": False, "emerging_rank_score": 77, "latest_price": history[-1]["close"]},
        ],
        path=analysis,
        cap=10,
    )
    from projects.alphahunter.nightly.directional_signals.signal_config import load_signal_config

    signal_config = load_signal_config()
    signal_config["input_files"] = {
        "analysis_universe_json": str(analysis),
        "latest_report_json": str(tmp_path / "missing_report.json"),
        "brain_v2_top_25_json": str(tmp_path / "missing_brain.json"),
        "top_25_json": str(tmp_path / "missing_top25.json"),
    }
    signal_config["output"] = {
        "signals_json": str(tmp_path / "signals.json"),
        "signals_md": str(tmp_path / "signals.md"),
        "signal_summary_json": str(tmp_path / "signal_summary.json"),
        "input_diagnostics_json": str(tmp_path / "signal_diag.json"),
        "input_diagnostics_md": str(tmp_path / "signal_diag.md"),
    }
    signal_path = tmp_path / "signal_config.json"
    signal_path.write_text(json.dumps(signal_config), encoding="utf-8")
    signals = DirectionalSignalEngine(signal_path).run(explicit_cli_opt_in=True)
    signal_tickers = {row["ticker"] for row in signals.get("signals", [])}
    assert "GROW" in signal_tickers
    tech_config = {
        "enabled": True,
        "mode": "shadow",
        "input_files": {"analysis_universe_json": str(analysis), "provider_cache_dir": str(cache_dir)},
        "price_history": {"minimum_days_required": 120, "use_adjusted_close": True, "fallback_to_close": True, "require_volume": True},
        "indicators": {},
        "signal_mapping": {},
        "composite_weights": {"trend": 35, "momentum": 25, "volume_confirmation": 25, "volatility_risk": 15},
    }
    technical = build_technical_indicators(tech_config)
    tech_tickers = {row.get("ticker") for row in technical.get("signals", [])}
    assert "GROW" in tech_tickers
    (tmp_path / "technical.json").write_text(json.dumps(technical), encoding="utf-8")
    plans = build_research_plans(
        {
            "input_files": {
                "directional_signals_json": str(tmp_path / "signals.json"),
                "technical_signals_json": str(tmp_path / "technical.json"),
                "provider_cache_dir": str(cache_dir),
            },
            "plan_generation": {"generate_for_signals": ["STRONG_BUY", "BUY", "WATCH", "SELL_REVIEW", "NEEDS_REVIEW"], "skip_signals": ["DATA_BLOCKED"], "risk_only_for_signals": ["AVOID"]},
            "price_levels": {"minimum_price_history_days": 120},
        }
    )
    plan_tickers = {row.get("ticker") for row in plans.get("cards", [])}
    assert "AAA" in signal_tickers
    assert "GROW" in signal_tickers
    assert "GROW" in plan_tickers
    grow_plan = next(row for row in plans.get("cards", []) if row.get("ticker") == "GROW")
    assert grow_plan.get("plan_status") == "generated"
    assert grow_plan.get("price_freshness") == "fresh"


def test_daily_bar_freshness_uses_completed_trading_session():
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from projects.alphahunter.nightly.daily_bar_freshness import daily_bar_is_fresh, latest_completed_session, sanitize_price_history

    monday_premarket = datetime(2026, 12, 28, 8, 30, tzinfo=ZoneInfo("America/New_York"))
    assert latest_completed_session(monday_premarket).isoformat() == "2026-12-24"
    assert daily_bar_is_fresh("2026-12-24", now=monday_premarket) is True
    monday_evening = datetime(2026, 12, 28, 21, 25, tzinfo=ZoneInfo("America/New_York"))
    assert latest_completed_session(monday_evening).isoformat() == "2026-12-28"
    assert daily_bar_is_fresh("2026-12-28", now=monday_evening) is True
    repaired = sanitize_price_history(
        [
            {"date": "2026-12-24", "open": 10, "high": 11, "low": 9, "close": 10.5, "volume": 1000},
            {"date": "2026-12-28", "open": 10.6, "high": 11.2, "low": 10.4, "close": None, "volume": 1100},
        ],
        session_quote=10.8,
        session_quote_date="2026-12-28",
    )
    assert repaired[-1]["close"] == 10.8
    dropped = sanitize_price_history(
        [
            {"date": "2026-12-24", "open": 10, "high": 11, "low": 9, "close": 10.5, "volume": 1000},
            {"date": "2026-12-28", "open": 10.6, "high": 11.2, "low": 10.4, "close": None, "volume": 1100},
        ]
    )
    assert dropped[-1]["date"] == "2026-12-24"
    prior_quote = sanitize_price_history(
        [
            {"date": "2026-12-24", "open": 10, "high": 11, "low": 9, "close": 10.5, "volume": 1000},
            {"date": "2026-12-28", "open": 10.6, "high": 11.2, "low": 10.4, "close": None, "volume": 1100},
        ],
        session_quote=10.5,
        session_quote_date="2026-12-24",
    )
    assert prior_quote[-1]["date"] == "2026-12-24"
    grace = datetime(2026, 12, 28, 16, 30, tzinfo=ZoneInfo("America/New_York"))
    assert latest_completed_session(grace).isoformat() == "2026-12-24"
    assert daily_bar_is_fresh("2026-12-24", now=grace) is True


def test_rate_limit_detection_reads_wrapped_provider_failures():
    from projects.alphahunter.nightly.core_watchlist.provider_refresh import _is_rate_limit

    class Router:
        failures = [{"ticker": "SHOP", "error_type": "ProviderResponseError", "error_message_sanitized": "YFRateLimitError: Too Many Requests"}]

    assert _is_rate_limit(RuntimeError("all providers failed for SHOP"), router=Router(), ticker="SHOP") is True


def test_share_count_adv_is_not_a_hard_gate(tmp_path):
    fixture = make_core_config(tmp_path)
    cache_dir = Path(fixture["config"]["input_files"]["provider_cache_dir"])
    payload = json.loads((cache_dir / "yfinance_AAA_all_1y.json").read_text(encoding="utf-8"))
    for row in payload["data"]["price_history"]:
        row["volume"] = 200_000
        row["close"] = 2000.0
        row["adjusted_close"] = 2000.0
    payload["data"]["latest_price"] = 2000.0
    (cache_dir / "yfinance_AAA_all_1y.json").write_text(json.dumps(payload), encoding="utf-8")
    result = build_core_watchlist(fixture["config"])
    aaa = next(row for row in result["records"] if row["ticker"] == "AAA")
    assert aaa["eligible"] is True
    assert "average_daily_volume_63d_below_minimum" not in aaa.get("exclusion_reasons", [])

