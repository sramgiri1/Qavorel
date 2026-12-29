from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from projects.alphahunter.automation.smart_profiles.profile_registry import get_profile, profile_names
from projects.alphahunter.automation.smart_profiles.profile_resolver import resolve_smart_profile
from projects.alphahunter.trading import finnhub_paper_ledger as ledger
from projects.alphahunter.trading import finnhub_paper_pipeline as pipeline
from projects.alphahunter.trading import finnhub_paper_report as report
from projects.alphahunter.trading.finnhub_paper_config import apply_slippage, load_finnhub_paper_config
from projects.alphahunter.trading.finnhub_paper_exits import refresh_and_manage_positions
from projects.alphahunter.trading.finnhub_paper_ledger import append_ledger_event, open_positions
from projects.alphahunter.trading.finnhub_paper_pipeline import run_finnhub_paper_pipeline
from projects.alphahunter.trading.finnhub_quote_client import fetch_finnhub_quote, quote_blockers
from projects.alphahunter.trading.finnhub_rate_limiter import FinnhubRateLimiter
from projects.alphahunter.trading.market_calendar import is_regular_session_open
from projects.alphahunter.trading.sandbox_paper_pipeline import run_sandbox_paper_pipeline


NY = ZoneInfo("America/New_York")
SESSION_NOW = datetime(2026, 12, 29, 11, 0, tzinfo=NY)
REPO_OUTPUT = Path("projects/alphahunter/output")


def _output_fingerprint(root: Path) -> dict[str, tuple[int, int]]:
    files: dict[str, tuple[int, int]] = {}
    if not root.exists():
        return files
    for path in root.rglob("*"):
        if path.is_file():
            stat = path.stat()
            files[str(path)] = (stat.st_mtime_ns, stat.st_size)
    return files


@pytest.fixture(autouse=True)
def isolate_paper(monkeypatch, tmp_path):
    before = _output_fingerprint(REPO_OUTPUT)
    out = tmp_path / "finnhub_paper"
    fill_out = tmp_path / "execution_fill"
    audit_out = tmp_path / "audit"
    sandbox_out = tmp_path / "sandbox_paper"
    monkeypatch.setattr(ledger, "OUT", out)
    monkeypatch.setattr(ledger, "LEDGER_JSON", out / "finnhub_paper_ledger.json")
    monkeypatch.setattr(ledger, "LEDGER_JSONL", out / "finnhub_paper_ledger.jsonl")
    monkeypatch.setattr(ledger, "POSITIONS_JSON", out / "finnhub_paper_positions.json")
    monkeypatch.setattr(ledger, "META_JSON", out / "finnhub_paper_meta.json")
    monkeypatch.setattr(pipeline, "OUT", out)
    monkeypatch.setattr(pipeline, "DEFAULT_DIGEST_JSON", tmp_path / "missing_digest.json")
    monkeypatch.setattr(report, "OUT", out)
    monkeypatch.setattr("projects.alphahunter.trading.execution_fill.execution_fill_diagnostics.OUT", fill_out)
    monkeypatch.setattr("projects.alphahunter.broker.broker_audit.AUDIT_DIR", audit_out)
    monkeypatch.setattr("projects.alphahunter.broker.broker_audit.AUDIT_JSONL", audit_out / "trade_audit_events.jsonl")
    monkeypatch.setattr("projects.alphahunter.broker.broker_audit.AUDIT_HTML", audit_out / "latest_trade_audit.html")
    monkeypatch.setattr("projects.alphahunter.trading.sandbox_paper_pipeline.OUT", sandbox_out)
    monkeypatch.setattr("projects.alphahunter.trading.sandbox_paper_email.OUT", sandbox_out)
    monkeypatch.setattr("projects.alphahunter.trading.risk_halt.OUT", tmp_path / "risk")
    monkeypatch.setattr("projects.alphahunter.trading.sandbox_paper_pipeline.DEFAULT_DIGEST_JSON", tmp_path / "missing_digest.json")
    monkeypatch.setattr("projects.alphahunter.trading.sandbox_paper_ledger.OUT", sandbox_out)
    monkeypatch.setattr("projects.alphahunter.trading.sandbox_paper_ledger.LEDGER_JSON", sandbox_out / "sandbox_paper_ledger.json")
    monkeypatch.setattr("projects.alphahunter.trading.sandbox_paper_ledger.LEDGER_JSONL", sandbox_out / "sandbox_paper_ledger.jsonl")
    monkeypatch.setattr("projects.alphahunter.trading.sandbox_paper_ledger.POSITIONS_JSON", sandbox_out / "sandbox_paper_positions.json")
    from projects.alphahunter.nightly.core_watchlist.sp500_constituents import load_bundled_sp500_constituents
    from projects.alphahunter.trading.execution_fill.execution_candidate_producers import (
        build_default_candidate_producers as real_build_producers,
    )

    def isolated_producers(static_candidates, **kwargs):
        producers = real_build_producers(static_candidates, **kwargs)
        kept = []
        for producer in producers:
            if getattr(producer, "path", None) is None:
                kept.append(producer)
                continue
            producer.skipped = True
            producer.skip_reason = "isolated_from_repo_output"
            producer.exhausted = True
            producer.exhaustion_reason = producer.skip_reason
        return kept

    monkeypatch.setattr(
        "projects.alphahunter.trading.execution_fill.execution_fill_engine.build_default_candidate_producers",
        isolated_producers,
    )
    monkeypatch.setattr(
        "projects.alphahunter.trading.finnhub_paper_eligibility.load_sp500_constituents",
        lambda _config=None: load_bundled_sp500_constituents(),
    )
    monkeypatch.setattr(
        "projects.alphahunter.trading.execution_fill.execution_fill_engine.SentimentRuntime",
        lambda *args, **kwargs: type("S", (), {"attach": staticmethod(lambda row, execution_mode=None: row)})(),
        raising=False,
    )
    monkeypatch.setattr(pipeline, "is_regular_session_open", lambda now=None: (True, None))
    monkeypatch.setattr("projects.alphahunter.trading.finnhub_paper_exits.is_regular_session_open", lambda now=None: (True, None))
    yield out
    after = _output_fingerprint(REPO_OUTPUT)
    assert after == before, "paper tests must not read-modify or write the repo output directory"


def ready_candidate(**overrides):
    row = {
        "ticker": "AAPL",
        "company_name": "Apple Inc.",
        "source_section": "S&P 500 Ready Setup",
        "signal": "BUY",
        "setup_type": "Balanced Setup",
        "readiness_badge": "Ready Now",
        "ready_to_enter": True,
        "plan_status": "Entry Zone Active",
        "current_price": 100.0,
        "ideal_entry_low": 98.0,
        "ideal_entry_high": 101.0,
        "target_1": 110.0,
        "target_2": 118.0,
        "invalidation": 94.0,
        "rr_from_current_price_to_target_2": 3.0,
        "time_horizon": "5-21 trading days",
        "activation_trigger": "Inside entry zone.",
        "atr_check": "Realistic",
        "volume_confirmation": "Positive",
        "relative_strength": "Outperforming",
        "price_freshness": "fresh",
        "complete_research_setup": True,
        "plan_geometry_status": "valid",
        "latest_news_checked": True,
        "news_gate_status": "passed",
        "catalyst_action": "allow_sandbox",
        "catalyst_risk_label": "Clear",
        "latest_material_headline": "No severe negative catalyst detected",
        "news_provider_used": "finnhub",
        "sentiment_gate_status": "passed",
        "sentiment_check_attempted": True,
    }
    row.update(overrides)
    return row


def digest_file(tmp_path, *items, section_id="sp500_top5", title="S&P 500 Top 5 Setups"):
    payload = {"sections": [{"section_id": section_id, "title": title, "items": list(items)}]}
    path = tmp_path / "digest.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def fresh_quote(ticker: str, price: float, *, age_seconds: float = 5.0, now: datetime | None = None) -> dict:
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    stamp = current.timestamp() - age_seconds
    return {
        "ticker": ticker,
        "provider": "finnhub",
        "ok": True,
        "last_price": price,
        "quote_timestamp": datetime.fromtimestamp(stamp, tz=timezone.utc).isoformat().replace("+00:00", "Z"),
        "fetched_at": current.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "quote_age_seconds": age_seconds,
        "blockers": [],
    }


def quote_fetcher_factory(prices: dict[str, float], *, stale: set[str] | None = None, missing: set[str] | None = None, zero: set[str] | None = None, now: datetime | None = None):
    stale = stale or set()
    missing = missing or set()
    zero = zero or set()
    clock = now or SESSION_NOW

    def fetch(symbols):
        out = {}
        for symbol in symbols:
            ticker = str(symbol).upper()
            if ticker in missing:
                out[ticker] = {"ticker": ticker, "ok": False, "last_price": None, "blockers": ["missing_quote"]}
            elif ticker in zero:
                out[ticker] = {"ticker": ticker, "ok": False, "last_price": 0, "blockers": ["zero_or_negative_quote"]}
            elif ticker in stale:
                quote = fresh_quote(ticker, prices.get(ticker, 100.0), age_seconds=120, now=clock)
                quote["ok"] = False
                quote["blockers"] = ["stale_quote"]
                out[ticker] = quote
            else:
                out[ticker] = fresh_quote(ticker, prices.get(ticker, 100.0), now=clock)
        return out

    return fetch


def test_freshness_window_is_sixty_seconds():
    assert load_finnhub_paper_config()["max_quote_age_seconds"] == 60
    stale = quote_blockers({"last_price": 100, "quote_timestamp": datetime.now(timezone.utc).timestamp() - 90, "fetched_at": None})
    fresh = quote_blockers({"last_price": 100, "quote_timestamp": datetime.now(timezone.utc).timestamp() - 10, "fetched_at": None})
    assert "stale_quote" in stale
    assert fresh == []


def test_missing_and_zero_quotes_are_rejected():
    assert "missing_quote" in quote_blockers({"last_price": None, "quote_timestamp": datetime.now(timezone.utc).timestamp()})
    assert "zero_or_negative_quote" in quote_blockers({"last_price": 0, "quote_timestamp": datetime.now(timezone.utc).timestamp()})


def test_finnhub_quote_without_timestamp_is_rejected_even_if_just_fetched():
    blockers = quote_blockers(
        {
            "last_price": 100,
            "quote_timestamp": None,
            "t": None,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }
    )
    assert "quote_timestamp_missing" in blockers


def test_slippage_is_modest_and_configurable():
    assert apply_slippage(100.0, side="BUY", slippage_bps=10) == 100.1
    assert apply_slippage(100.0, side="SELL", slippage_bps=10) == 99.9
    cfg = load_finnhub_paper_config({"slippage_bps": 25})
    assert cfg["slippage_bps"] == 25
    assert cfg["limits"]["max_single_order_notional"] == 500
    assert cfg["limits"]["max_daily_order_notional"] == 1000
    assert cfg["limits"]["sandbox_max_new_positions_per_day"] == 5


def test_regular_session_helper_blocks_weekend_and_overnight():
    saturday = datetime(2026, 12, 26, 11, 0, tzinfo=NY)
    overnight = datetime(2026, 12, 29, 8, 0, tzinfo=NY)
    open_session = datetime(2026, 12, 29, 11, 0, tzinfo=NY)
    assert is_regular_session_open(saturday)[0] is False
    assert is_regular_session_open(overnight)[0] is False
    assert is_regular_session_open(open_session)[0] is True


def test_paper_pipeline_records_simulated_buy_without_etrade(monkeypatch, tmp_path):
    def boom(*args, **kwargs):
        raise AssertionError("E*TRADE must not be called from Finnhub paper mode")

    monkeypatch.setattr("projects.alphahunter.providers.etrade_market_data_provider.ETradeMarketDataProvider", boom)
    monkeypatch.setattr("projects.alphahunter.broker.etrade.etrade_client.ETradeClient", boom)
    monkeypatch.setattr("projects.alphahunter.trading.sandbox_paper_pipeline.ETradeMarketDataProvider", boom)
    digest = digest_file(tmp_path, ready_candidate())
    result = run_finnhub_paper_pipeline(
        {"email": {"enabled": False}, "_news_provider": "finnhub"},
        digest_json_path=digest,
        quote_fetcher=quote_fetcher_factory({"AAPL": 100.0, "SPY": 500.0}),
        now=SESSION_NOW,
        max_orders=1,
    )
    assert result["etrade_called"] is False
    assert result["placed_count"] == 1
    positions = open_positions()
    assert positions[0]["ticker"] == "AAPL"
    assert positions[0]["average_buy_price"] == 100.1
    assert positions[0]["net_quantity"] * positions[0]["average_buy_price"] <= 500.001
    assert Path(result["output_paths"]["performance_json"]).is_relative_to(tmp_path)
    assert result["output_paths"]["performance_json"].endswith("latest_finnhub_paper_performance.json")
    assert not (tmp_path / "sandbox_paper" / "sandbox_paper_ledger.json").exists()


def test_stale_quote_does_not_fill(monkeypatch, tmp_path):
    digest = digest_file(tmp_path, ready_candidate())
    result = run_finnhub_paper_pipeline(
        {"email": {"enabled": False}, "_news_provider": "finnhub"},
        digest_json_path=digest,
        quote_fetcher=quote_fetcher_factory({"AAPL": 100.0, "SPY": 500.0}, stale={"AAPL"}),
        now=SESSION_NOW,
        max_orders=1,
    )
    assert result["placed_count"] == 0
    assert open_positions() == []


def test_closed_market_blocks_new_fills(monkeypatch, tmp_path):
    monkeypatch.setattr(pipeline, "is_regular_session_open", lambda now=None: (False, "market_closed"))
    digest = digest_file(tmp_path, ready_candidate())
    result = run_finnhub_paper_pipeline(
        {"email": {"enabled": False}},
        digest_json_path=digest,
        quote_fetcher=quote_fetcher_factory({"AAPL": 100.0, "SPY": 500.0}),
        now=SESSION_NOW,
    )
    assert result["status"] == "blocked"
    assert "market_closed" in result["preflight_errors"]
    assert result["placed_count"] == 0


def test_ledger_read_error_fails_closed(monkeypatch, tmp_path):
    def fail(*args, **kwargs):
        raise ledger.PaperLedgerError("unreadable")

    monkeypatch.setattr(pipeline, "daily_paper_usage", fail)
    digest = digest_file(tmp_path, ready_candidate())
    result = run_finnhub_paper_pipeline(
        {"email": {"enabled": False}},
        digest_json_path=digest,
        quote_fetcher=quote_fetcher_factory({"AAPL": 100.0, "SPY": 500.0}),
        now=SESSION_NOW,
    )
    assert result["status"] == "blocked"
    assert any("ledger_read_failed" in item for item in result["preflight_errors"])


def test_stop_exit_records_realized_pnl(monkeypatch):
    append_ledger_event(
        {
            "action": "BUY",
            "ticker": "AAPL",
            "quantity": 2,
            "filled_quantity": 2,
            "average_fill_price": 100.0,
            "fill_price": 100.0,
            "place_status": "succeeded",
            "fill_status": "filled",
            "invalidation": 94.0,
            "target_1": 110.0,
            "entry_date": "2026-12-28",
            "session_date": "2026-12-28",
            "placed_at": "2026-12-28T15:00:00Z",
        }
    )
    result = refresh_and_manage_positions(
        quote_fetcher=quote_fetcher_factory({"AAPL": 93.0, "SPY": 500.0}),
        now=SESSION_NOW,
    )
    assert result["closed_count"] == 1
    assert result["exits"][0]["reason"] == "invalidation"
    assert open_positions() == []
    perf = report.write_performance_report(quote_fetcher=quote_fetcher_factory({"SPY": 505.0}))
    assert perf["closed_trade_count"] == 1
    assert perf["realized_pnl"] < 0
    assert perf["win_rate"] == 0


def test_manual_close_and_performance_vs_spy():
    append_ledger_event(
        {
            "action": "BUY",
            "ticker": "MSFT",
            "quantity": 1,
            "filled_quantity": 1,
            "average_fill_price": 200.0,
            "fill_price": 200.0,
            "place_status": "succeeded",
            "fill_status": "filled",
            "invalidation": 190.0,
            "target_1": 220.0,
            "session_date": "2026-12-28",
            "placed_at": "2026-12-28T15:00:00Z",
        }
    )
    ledger.save_meta({"started_at": "2026-12-28T15:00:00Z", "spy_start_price": 500.0})
    refresh_and_manage_positions(
        close_tickers=["MSFT"],
        quote_fetcher=quote_fetcher_factory({"MSFT": 210.0, "SPY": 510.0}),
        now=SESSION_NOW,
    )
    perf = report.write_performance_report(quote_fetcher=quote_fetcher_factory({"SPY": 510.0}))
    assert perf["closed_trade_count"] == 1
    assert perf["realized_pnl"] > 0
    assert perf["spy"]["return_pct"] == 2.0
    html = Path(perf["output_paths"]["performance_html"]).read_text(encoding="utf-8")
    assert "Qavorel Finnhub Paper Performance" in html
    snapshot = json.loads(Path(perf["output_paths"]["portfolio_snapshot"]).read_text(encoding="utf-8"))
    assert snapshot["environment"] == "finnhub_paper"


def test_risk_caps_are_not_raised():
    cfg = load_finnhub_paper_config({"limits": {"max_single_order_notional": 5000, "max_daily_order_notional": 9000, "sandbox_max_new_positions_per_day": 50}})
    assert cfg["limits"]["max_single_order_notional"] == 500
    assert cfg["limits"]["max_daily_order_notional"] == 1000
    assert cfg["limits"]["sandbox_max_new_positions_per_day"] == 5


def test_api_key_is_not_logged(monkeypatch):
    captured = {}

    class FakeResponse:
        status = 200

        def read(self):
            return json.dumps({"c": 190.5, "d": 1.2, "dp": 0.6, "h": 191, "l": 189, "o": 189.5, "pc": 189.3, "t": int(datetime.now(timezone.utc).timestamp())}).encode()

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def opener(url, timeout=10):
        captured["url"] = url
        return FakeResponse()

    quote = fetch_finnhub_quote("AAPL", api_key="super-secret-finnhub-key", opener=opener)
    assert quote["ok"] is True
    assert "super-secret-finnhub-key" not in json.dumps({k: v for k, v in quote.items() if k != "endpoint"})
    assert "super-secret-finnhub-key" in captured["url"]


def test_rate_limiter_blocks_until_window_allows():
    limiter = FinnhubRateLimiter(max_calls=2, window_seconds=0.05)
    limiter.acquire()
    limiter.acquire()
    started = datetime.now(timezone.utc)
    limiter.acquire()
    elapsed = (datetime.now(timezone.utc) - started).total_seconds()
    assert elapsed >= 0.04


def test_paper_profiles_disable_etrade_and_email():
    assert "paper-5" in profile_names()
    profile = get_profile("paper-5")
    assert profile is not None
    assert profile.execution_mode == "finnhub_paper"
    assert profile.expanded_flags["disable_etrade_market_data"] is True
    assert profile.expanded_flags["sandbox_paper_ready_now"] is False
    assert profile.expanded_flags["skip_email"] is True
    assert profile.expanded_flags["news_provider"] == "finnhub"
    from argparse import Namespace

    args = Namespace(
        smart_profile="paper-5",
        profile_override=[],
        profile_config=None,
        confirm_sandbox_batch_place=False,
        confirm_sandbox_sell=False,
        confirm_production_preview=False,
        confirm_live_canary=False,
        confirm_live_place=False,
        etrade_quote_env="production",
        etrade_market_data=False,
        disable_etrade_market_data=False,
        sandbox_paper_ready_now=False,
    )
    resolution = resolve_smart_profile(args)
    assert resolution is not None
    assert not resolution.errors
    assert args.finnhub_paper_ready_now is True
    assert args.disable_etrade_market_data is True


def test_live_profiles_remain_locked():
    live = get_profile("live-5")
    assert live is not None and live.locked is True
    sandbox = get_profile("sandbox-5")
    assert sandbox is not None
    assert sandbox.expanded_flags["etrade_market_data"] is True
    assert sandbox.safety_requirements["stale_quote_blocked"] is True


def test_sandbox_pipeline_still_requires_etrade_quotes(monkeypatch, tmp_path):
    called = {"etrade": False}

    class TrackingProvider:
        def __init__(self, *args, **kwargs):
            called["etrade"] = True

        def fetch_quotes(self, symbols, **kwargs):
            return {"snapshots": []}

    monkeypatch.setattr("projects.alphahunter.trading.sandbox_paper_pipeline.ETradeMarketDataProvider", TrackingProvider)
    digest = digest_file(tmp_path, ready_candidate())
    try:
        run_sandbox_paper_pipeline(
            {"email": {"enabled": False}, "market_data_primary": "etrade", "etrade_market_data": {"enabled": True}, "require_realtime_quotes": True},
            digest_json_path=digest,
            preview_only=True,
            confirm_place=False,
            send_email=False,
        )
    except Exception:
        pass
    assert called["etrade"] is True


def test_http_error_status_is_recorded_and_429_is_retried(monkeypatch):
    import urllib.error
    from io import BytesIO

    calls = {"count": 0}

    def opener(url, timeout=10):
        calls["count"] += 1
        if calls["count"] == 1:
            raise urllib.error.HTTPError(url, 429, "Too Many Requests", hdrs=None, fp=BytesIO(b""))
        class FakeResponse:
            def read(self):
                return json.dumps({"c": 12.54, "t": int(datetime.now(timezone.utc).timestamp())}).encode()
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
        return FakeResponse()

    monkeypatch.setattr("projects.alphahunter.trading.finnhub_http.time.sleep", lambda *_args, **_kwargs: None)
    quote = fetch_finnhub_quote("F", api_key="test-key", opener=opener)
    assert calls["count"] == 2
    assert quote["ok"] is True

    def always_429(url, timeout=10):
        raise urllib.error.HTTPError(url, 429, "Too Many Requests", hdrs=None, fp=BytesIO(b""))

    failed = fetch_finnhub_quote("F", api_key="test-key", opener=always_429)
    assert failed["ok"] is False
    assert "HTTPError:429" in ",".join(failed.get("blockers") or [])


def test_core_eligibility_rejects_ford_below_twenty():
    from projects.alphahunter.nightly.core_watchlist.eligibility import evaluate_core_eligibility

    reasons = evaluate_core_eligibility(
        latest_price=12.54,
        market_cap=50_000_000_000,
        price_history_days=800,
        median_dollar_volume_63d=300_000_000,
        median_dollar_volume_252d=200_000_000,
        average_volume_63d=10_000_000,
        market_data_present=True,
    )
    assert "price_below_minimum" in reasons


def _ford_ready_setup(**overrides):
    row = ready_candidate(
        ticker="F",
        company_name="Ford Motor Company",
        source_section="Market Ready Setup",
        current_price=12.54,
        ideal_entry_low=12.20,
        ideal_entry_high=12.80,
        target_1=13.80,
        target_2=15.20,
        invalidation=11.70,
        rr_from_current_price_to_target_2=3.0,
    )
    row.update(overrides)
    return row


def test_paper_path_rejects_sp500_ford_from_market_ready_setup(tmp_path):
    digest = digest_file(
        tmp_path,
        _ford_ready_setup(),
        section_id="research_plans",
        title="Market Ready Setup",
    )
    result = run_finnhub_paper_pipeline(
        {"email": {"enabled": False}, "_news_provider": "finnhub"},
        digest_json_path=digest,
        quote_fetcher=quote_fetcher_factory({"F": 12.54, "SPY": 500.0}),
        now=SESSION_NOW,
        max_orders=1,
    )
    assert result["placed_count"] == 0
    assert open_positions() == []
    reasons = " ".join(str(item.get("reason") or item.get("rejection_reason") or item) for item in result["rejected_candidates"])
    fill_reasons = " ".join(
        str(item.get("reason") or item.get("rejection_reason") or item)
        for item in (result.get("execution_fill") or {}).get("rejections") or []
    )
    assert "price_below_minimum" in f"{reasons} {fill_reasons}"


def test_paper_path_allows_non_sp500_name_below_twenty(tmp_path):
    digest = digest_file(
        tmp_path,
        ready_candidate(
            ticker="EMRG",
            company_name="Emerging Example",
            source_section="Emerging Ready Entry",
            current_price=12.54,
            ideal_entry_low=12.20,
            ideal_entry_high=12.80,
            target_1=13.80,
            target_2=15.20,
            invalidation=11.70,
        ),
        section_id="emerging_leaders",
        title="Emerging Ready Entry",
    )
    result = run_finnhub_paper_pipeline(
        {"email": {"enabled": False}, "_news_provider": "finnhub"},
        digest_json_path=digest,
        quote_fetcher=quote_fetcher_factory({"EMRG": 12.54, "SPY": 500.0}),
        now=SESSION_NOW,
        max_orders=1,
    )
    assert result["placed_count"] == 1
    assert open_positions()[0]["ticker"] == "EMRG"
