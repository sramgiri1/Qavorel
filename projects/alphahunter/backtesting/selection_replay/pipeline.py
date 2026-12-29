"""Replay the nightly bootstrap pipeline with a pinned clock and isolated outputs."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from projects.alphahunter.nightly.config import REPO_ROOT, set_output_root
from projects.alphahunter.nightly.core_watchlist.core_watchlist_integration import run_sp500_top5
from projects.alphahunter.nightly.core_watchlist.nightly_bootstrap import bootstrap_sp500_nightly_inputs
from projects.alphahunter.nightly.core_watchlist.provider_cache_loader import clear_provider_cache_memo
from projects.alphahunter.nightly.emerging_leaders.emerging_integration import run_emerging_leaders
from projects.alphahunter.nightly.replay_clock import pin_clock

from .constituents import constituents_as_of
from .prices import load_actions, pit_history

LIVE_CACHE = REPO_ROOT / "projects/alphahunter/output/nightly/provider_cache"
FUNDAMENTALS_SNAPSHOT = "fundamentals_snapshot.json"
FUNDAMENTAL_FIELDS = (
    "market_cap",
    "shares_outstanding",
    "revenue_growth",
    "earnings_growth",
    "gross_margin",
    "operating_margin",
    "profit_margin",
    "free_cash_flow",
    "free_cash_flow_ttm",
    "total_debt",
    "total_cash",
    "debt_to_equity",
    "return_on_equity",
    "average_volume",
)


def load_live_fundamentals(cache_dir: Path | None = None, tickers: list[str] | None = None) -> dict[str, dict]:
    snapshot = Path(cache_dir) / FUNDAMENTALS_SNAPSHOT if cache_dir else None
    result: dict[str, dict] = {}
    if snapshot and snapshot.exists():
        payload = json.loads(snapshot.read_text(encoding="utf-8"))
        if isinstance(payload, dict) and payload:
            result = {str(key).upper(): _slim_fundamentals(value) for key, value in payload.items() if isinstance(value, dict)}
    if not result and LIVE_CACHE.exists():
        from projects.alphahunter.nightly.core_watchlist.provider_cache_loader import load_provider_cache

        for path in LIVE_CACHE.glob("canonical_*_all.json"):
            ticker = path.name[len("canonical_") : -len("_all.json")].upper()
            data, _ = load_provider_cache(ticker, LIVE_CACHE)
            if data:
                result[ticker] = _slim_fundamentals(data)
    missing = [ticker for ticker in (tickers or []) if ticker.upper() not in result]
    if missing:
        result.update(_fetch_missing_fundamentals(missing))
    if snapshot and result:
        snapshot.parent.mkdir(parents=True, exist_ok=True)
        snapshot.write_text(json.dumps(result) + "\n", encoding="utf-8")
    return result


def _slim_fundamentals(data: dict[str, Any]) -> dict[str, Any]:
    keep = ("company_name", "sector", "industry", "latest_price", *FUNDAMENTAL_FIELDS)
    return {key: data.get(key) for key in keep if data.get(key) not in {None, ""}}


def _fetch_missing_fundamentals(tickers: list[str]) -> dict[str, dict[str, Any]]:
    fetched: dict[str, dict[str, Any]] = {}
    try:
        import yfinance as yf
    except Exception:
        return fetched
    for ticker in tickers:
        try:
            info = yf.Ticker(str(ticker).upper().replace(".", "-")).info or {}
        except Exception:
            continue
        row = _slim_fundamentals(
            {
                "company_name": info.get("shortName") or info.get("longName"),
                "sector": info.get("sector"),
                "industry": info.get("industry"),
                "latest_price": info.get("currentPrice") or info.get("regularMarketPrice"),
                "market_cap": info.get("marketCap"),
                "shares_outstanding": info.get("sharesOutstanding"),
                "revenue_growth": info.get("revenueGrowth"),
                "earnings_growth": info.get("earningsGrowth"),
                "gross_margin": info.get("grossMargins"),
                "operating_margin": info.get("operatingMargins"),
                "profit_margin": info.get("profitMargins"),
                "free_cash_flow": info.get("freeCashflow"),
                "debt_to_equity": info.get("debtToEquity"),
                "return_on_equity": info.get("returnOnEquity"),
                "average_volume": info.get("averageVolume"),
            }
        )
        if row:
            fetched[ticker.upper()] = row
    return fetched


def pin_as_of(as_of: str) -> None:
    pin_clock(datetime.fromisoformat(f"{as_of}T18:00:00").replace(tzinfo=ZoneInfo("America/New_York")))


def write_pit_inputs(
    *,
    output_root: Path,
    cache_dir: Path,
    histories: dict[str, dict[str, Any]],
    as_of: str,
    fundamentals: dict[str, dict[str, Any]] | None = None,
) -> None:
    fundamentals = fundamentals or {}
    provider_dir = output_root / "nightly" / "provider_cache"
    provider_dir.mkdir(parents=True, exist_ok=True)
    members = constituents_as_of(as_of)
    bundled = _bundled_meta()
    constituents = []
    for ticker, payload in histories.items():
        actions = load_actions(cache_dir, ticker)
        series = pit_history(
            payload.get("price_history") or [],
            as_of=as_of,
            splits=actions.get("splits") or [],
            dividends=actions.get("dividends") or [],
            already_unadjusted=bool(payload.get("split_unadjusted")),
        )
        if not series:
            continue
        last = series[-1]
        live = fundamentals.get(ticker) or {}
        latest = last.get("traded_close") or last.get("close")
        live_price = live.get("latest_price")
        live_cap = live.get("market_cap")
        pit_cap = None
        # Put the as-of price on the same split basis as today's price before scaling cap.
        split_factor = 1.0
        for event in actions.get("splits") or []:
            if str(event.get("date") or "") > as_of and event.get("ratio"):
                split_factor *= float(event["ratio"])
        as_of_on_today_basis = None if latest in {None, ""} else float(latest) / (split_factor or 1.0)
        if live_cap not in {None, ""} and live_price not in {None, "", 0} and as_of_on_today_basis:
            pit_cap = float(live_cap) * (as_of_on_today_basis / float(live_price))
        data = {
            "ticker": ticker,
            "company_name": live.get("company_name") or payload.get("company_name") or ticker,
            "sector": live.get("sector") or payload.get("sector") or (bundled.get(ticker) or {}).get("sector") or "Unknown",
            "industry": live.get("industry") or payload.get("industry") or "",
            "latest_price": latest,
            "market_cap": pit_cap,
            "price_history": series,
            "cached_at": f"{as_of}T22:00:00Z",
            "session_date": as_of,
        }
        for field in FUNDAMENTAL_FIELDS:
            if field == "market_cap":
                continue
            if live.get(field) not in {None, ""}:
                data[field] = live.get(field)
        cache_payload = {
            "cached_at": f"{as_of}T22:00:00Z",
            "session_date": as_of,
            "data": data,
        }
        (provider_dir / f"canonical_{ticker}_all.json").write_text(json.dumps(cache_payload), encoding="utf-8")
        if ticker in set(members):
            constituents.append(
                {
                    "symbol": ticker,
                    "name": live.get("company_name") or payload.get("company_name") or ticker,
                    "sector": live.get("sector") or payload.get("sector") or (bundled.get(ticker) or {}).get("sector") or "Unknown",
                    "industry": live.get("industry") or payload.get("industry") or "",
                }
            )
    core_dir = output_root / "nightly" / "core_watchlist"
    core_dir.mkdir(parents=True, exist_ok=True)
    (core_dir / "sp500_constituents_cache.json").write_text(
        json.dumps({"constituents": constituents, "source": "historical_as_of", "as_of": as_of}),
        encoding="utf-8",
    )
    # Empty optional inputs so loaders cannot fall back to today's news or sector files.
    for relative in (
        "nightly/news/latest_catalysts.json",
        "nightly/sector_watchlists/latest_sector_watchlists.json",
        "nightly/latest_report.json",
        "nightly/top_25.json",
        "nightly/brain_v2_top_25.json",
    ):
        path = output_root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_text("{}\n", encoding="utf-8")
    clear_provider_cache_memo()


def run_nightly_pipeline_as_of(output_root: Path) -> dict[str, Any]:
    set_output_root(Path(output_root).resolve())
    try:
        bootstrap = bootstrap_sp500_nightly_inputs(provider_mode="cache-only", skip_provider_refresh=True, force=True)
        picks = run_sp500_top5(top_n=5)
        emerging = run_emerging_leaders(top_n=5, universe="market")
        return {"bootstrap": bootstrap, "picks": picks, "emerging": emerging}
    finally:
        set_output_root(None)
        pin_clock_reset()


def _bundled_meta() -> dict[str, dict[str, Any]]:
    from projects.alphahunter.nightly.core_watchlist.sp500_constituents import BUNDLED_SP500_PATH

    payload = json.loads(BUNDLED_SP500_PATH.read_text(encoding="utf-8"))
    return {str(row.get("symbol") or "").upper(): row for row in payload.get("constituents", []) if row.get("symbol")}


def pin_clock_reset() -> None:
    from projects.alphahunter.nightly.replay_clock import pin_clock

    pin_clock(None)


def plans_from_pipeline(result: dict[str, Any], as_of: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    core = []
    for item in (result.get("picks") or {}).get("top5") or []:
        core.append(_plan_from_pick(item, as_of))
    emerging = []
    for item in (result.get("emerging") or {}).get("emerging_leaders") or []:
        emerging.append(_plan_from_pick(item, as_of))
    return core, emerging


def _plan_from_pick(item: dict[str, Any], as_of: str) -> dict[str, Any]:
    zone = str(item.get("entry_zone") or "")
    parts = [part.replace("$", "").strip() for part in zone.split("-")]
    low = item.get("ideal_entry_low")
    high = item.get("ideal_entry_high")
    try:
        if low is None and parts and parts[0]:
            low = float(parts[0])
        if high is None and len(parts) > 1:
            high = float(parts[1])
    except ValueError:
        pass
    return {
        "ticker": item.get("ticker"),
        "signal_date": as_of,
        "plan_status": item.get("plan_status") or item.get("pre_breakout_stage") or item.get("setup_type"),
        "pre_breakout_stage": item.get("pre_breakout_stage"),
        "ideal_entry_low": low,
        "ideal_entry_high": high,
        "trigger_price": item.get("trigger_price") or item.get("breakout_level"),
        "target_1": item.get("target_1"),
        "target_2": item.get("target_2"),
        "invalidation": item.get("invalidation_level") or item.get("invalidation"),
        "time_horizon": item.get("time_horizon"),
        "review_window_days": item.get("review_window_days"),
        "sp500_member": item.get("sp500_member"),
    }
