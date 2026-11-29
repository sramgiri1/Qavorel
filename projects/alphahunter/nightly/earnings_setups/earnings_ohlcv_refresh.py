"""Refresh OHLCV for earnings setup generation."""

from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.nightly.providers.fmp_provider import FMPProvider
from projects.alphahunter.nightly.providers.provider_types import TickerData
from projects.alphahunter.nightly.providers.yfinance_provider import YFinanceProvider
from projects.alphahunter.nightly.research_plans.price_history_loader import discover_local_price_history

from .earnings_setup_types import EarningsSetupRefreshConfig


OUTPUT_DIR = Path("projects/alphahunter/output/data/earnings_calendar/setup_refresh")
OHLCV_JSON = OUTPUT_DIR / "latest_earnings_ohlcv_refresh.json"
OHLCV_HTML = OUTPUT_DIR / "latest_earnings_ohlcv_refresh.html"


def refresh_ohlcv_for_earnings_candidates(
    candidates: list[dict[str, Any]],
    *,
    plan_config: dict[str, Any],
    provider_config: dict[str, Any] | None = None,
    refresh_config: EarningsSetupRefreshConfig | None = None,
) -> dict[str, Any]:
    cfg = refresh_config or EarningsSetupRefreshConfig.from_config(plan_config)
    diagnostics: list[dict[str, Any]] = []
    yfinance_calls = 0
    fmp_calls = 0
    for row in candidates:
        ticker = str(row.get("ticker") or "").upper()
        if not _should_attempt(row, cfg):
            _mark_skipped(row, "blocked before OHLCV refresh")
            diagnostics.append(_diag(row, "skipped_early_blocked"))
            continue
        row["ohlcv_refresh_attempted"] = True
        row["quote_ohlcv_mismatch_threshold_pct"] = cfg.quote_ohlcv_mismatch_threshold_pct
        local_history, local_source = discover_local_price_history(ticker, row, plan_config)
        local_status = _history_status(local_history, cfg)
        if local_status["fresh"]:
            _apply_history(row, local_history, provider="local_cache", source=local_source, status=local_status, api_call_used=False)
            diagnostics.append(_diag(row, "cache_fresh"))
            continue
        if yfinance_calls < cfg.max_yfinance_ohlcv_calls:
            yfinance_calls += 1
            events, status = _fetch_yfinance(ticker, cfg)
            if status.get("fresh"):
                _apply_history(row, events, provider="yfinance", source="yfinance", status=status, api_call_used=True)
                diagnostics.append(_diag(row, "yfinance_refreshed"))
                continue
            row.setdefault("warnings", []).append(status.get("reason") or "yfinance OHLCV refresh failed")
        if cfg.use_fmp_historical_fallback and fmp_calls < cfg.max_fmp_ohlcv_calls:
            fmp_calls += 1
            events, status = _fetch_fmp(ticker, provider_config or {}, cfg)
            if status.get("fresh"):
                _apply_history(row, events, provider="fmp", source="fmp", status=status, api_call_used=True)
                diagnostics.append(_diag(row, "fmp_refreshed"))
                continue
            row.setdefault("warnings", []).append(status.get("reason") or "FMP OHLCV refresh failed")
        row["ohlcv_freshness_status"] = "unavailable" if not local_history else "stale"
        row["ohlcv_provider"] = local_source or "unavailable"
        row["ohlcv_refresh_status"] = "failed"
        row["setup_unavailable_reason"] = _reason_from_status(local_status)
        row["setup_not_available_missing_fields"] = ["fresh_ohlcv", "ATR", "entry zone", "target", "invalidation", "R/R"]
        diagnostics.append(_diag(row, "refresh_failed"))
    payload = {
        "generated_at": _now(),
        "config": cfg.to_dict(),
        "ticker_count": len(candidates),
        "ohlcv_refresh_attempted": sum(1 for row in candidates if row.get("ohlcv_refresh_attempted")),
        "ohlcv_refresh_succeeded": sum(1 for row in candidates if row.get("ohlcv_refresh_status") in {"cache_fresh", "refreshed"}),
        "ohlcv_refresh_failed": sum(1 for row in candidates if row.get("ohlcv_refresh_status") == "failed"),
        "skipped_early_blocked_count": sum(1 for row in candidates if row.get("ohlcv_refresh_status") == "skipped_early_blocked"),
        "yfinance_ohlcv_calls": yfinance_calls,
        "fmp_ohlcv_calls": fmp_calls,
        "diagnostics": diagnostics,
    }
    payload["output_paths"] = write_ohlcv_refresh_outputs(payload)
    return payload


def write_ohlcv_refresh_outputs(payload: dict[str, Any]) -> dict[str, str]:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    OHLCV_JSON.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    OHLCV_HTML.write_text(_render_ohlcv_html(payload), encoding="utf-8")
    return {"ohlcv_refresh_json": str(OHLCV_JSON), "ohlcv_refresh_html": str(OHLCV_HTML)}


def _should_attempt(row: dict[str, Any], cfg: EarningsSetupRefreshConfig) -> bool:
    if not cfg.enabled or not cfg.refresh_ohlcv_for_liquidity_passed:
        return False
    if cfg.skip_early_blocked_candidates and row.get("eligible_for_setup_engine") is False:
        return False
    if str(row.get("liquidity_status") or "") != "passed":
        return False
    if not _num(row.get("current_price")):
        return False
    if str(row.get("quote_freshness_status") or row.get("price_freshness") or "fresh").lower() == "stale":
        return False
    return True


def _mark_skipped(row: dict[str, Any], reason: str) -> None:
    row["ohlcv_refresh_attempted"] = False
    row["ohlcv_refresh_status"] = "skipped_early_blocked"
    row.setdefault("ohlcv_freshness_status", "not_checked_early_block")
    row.setdefault("technical_freshness_status", "not_checked_early_block")
    row.setdefault("setup_plan_freshness_status", "not_checked_early_block")
    row.setdefault("setup_unavailable_reason", reason)


def _apply_history(row: dict[str, Any], history: list[dict[str, Any]], *, provider: str, source: str, status: dict[str, Any], api_call_used: bool) -> None:
    row["price_history"] = history
    row["ohlcv_provider"] = provider
    row["ohlcv_source"] = source
    row["ohlcv_freshness_status"] = "fresh"
    row["ohlcv_refresh_status"] = "refreshed" if api_call_used else "cache_fresh"
    row["ohlcv_last_bar_date"] = status.get("latest_date")
    row["ohlcv_age_trading_days"] = status.get("age_trading_days")
    row["ohlcv_bar_count"] = len(history)
    row["setup_plan_freshness_status"] = "ohlcv_fresh"
    mismatch = _quote_ohlcv_mismatch(row, status)
    if mismatch:
        row["ohlcv_quote_mismatch"] = True
        row["setup_refresh_blocked"] = True
        row["setup_unavailable_reason"] = mismatch
        row["setup_not_available_missing_fields"] = ["quote/OHLCV sanity check"]


def _fetch_yfinance(ticker: str, cfg: EarningsSetupRefreshConfig) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    result = YFinanceProvider({"enabled": True}, {}).get_price_history(ticker, period="1y")
    if not result.success or not result.data:
        return [], {"fresh": False, "reason": "; ".join(result.errors or ["yfinance OHLCV unavailable"])}
    history = result.data.price_history
    status = _history_status(history, cfg)
    if not status["fresh"]:
        status["reason"] = status.get("reason") or "yfinance OHLCV stale or insufficient"
    return history, status


def _fetch_fmp(ticker: str, provider_config: dict[str, Any], cfg: EarningsSetupRefreshConfig) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    result = FMPProvider({"enabled": True}, provider_config).get_price_history(ticker, period="1y")
    if not result.success or not result.data:
        return [], {"fresh": False, "reason": "; ".join(result.errors or ["FMP OHLCV unavailable"])}
    history = result.data.price_history if isinstance(result.data, TickerData) else []
    status = _history_status(history, cfg)
    if not status["fresh"]:
        status["reason"] = status.get("reason") or "FMP OHLCV stale or insufficient"
    return history, status


def _history_status(history: list[dict[str, Any]], cfg: EarningsSetupRefreshConfig) -> dict[str, Any]:
    rows = _normalize_history(history)
    if len(rows) < cfg.minimum_ohlcv_bars:
        return {"fresh": False, "bar_count": len(rows), "reason": f"insufficient OHLCV bars: {len(rows)} < {cfg.minimum_ohlcv_bars}"}
    latest = rows[-1]
    latest_date = str(latest.get("date") or "")[:10]
    age = _trading_day_age(latest_date)
    if age is None:
        return {"fresh": False, "bar_count": len(rows), "latest_date": latest_date, "reason": "latest OHLCV bar date invalid"}
    if age > cfg.max_age_trading_days:
        return {"fresh": False, "bar_count": len(rows), "latest_date": latest_date, "age_trading_days": age, "reason": f"OHLCV stale: {age} trading days old"}
    return {"fresh": True, "bar_count": len(rows), "latest_date": latest_date, "age_trading_days": age, "latest_close": _num(latest.get("adjusted_close") or latest.get("close"))}


def _normalize_history(history: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for row in history or []:
        date = row.get("date") or row.get("Date") or row.get("timestamp")
        close = _num(row.get("adjusted_close") or row.get("adj_close") or row.get("close") or row.get("Close"))
        high = _num(row.get("high") or row.get("High"))
        low = _num(row.get("low") or row.get("Low"))
        open_value = _num(row.get("open") or row.get("Open"))
        volume = _num(row.get("volume") or row.get("Volume"))
        if date and close is not None and high is not None and low is not None and open_value is not None and volume is not None:
            item = dict(row)
            item.update({"date": str(date)[:10], "open": open_value, "high": high, "low": low, "close": close, "adjusted_close": close, "volume": volume})
            rows.append(item)
    return sorted(rows, key=lambda item: item["date"])


def _quote_ohlcv_mismatch(row: dict[str, Any], status: dict[str, Any]) -> str:
    quote = _num(row.get("current_price"))
    close = _num(status.get("latest_close"))
    threshold = _num(row.get("quote_ohlcv_mismatch_threshold_pct")) or EarningsSetupRefreshConfig().quote_ohlcv_mismatch_threshold_pct
    if not quote or not close:
        return ""
    diff_pct = abs(quote - close) / close * 100
    if diff_pct > float(threshold):
        return f"quote/OHLCV mismatch: quote differs from latest close by {diff_pct:.1f}%"
    return ""


def _trading_day_age(date_value: str) -> int | None:
    try:
        latest = datetime.fromisoformat(date_value[:10]).date()
    except ValueError:
        return None
    today = datetime.now(timezone.utc).date()
    if latest > today:
        return 0
    days = 0
    current = latest
    while current < today:
        current = current.fromordinal(current.toordinal() + 1)
        if current.weekday() < 5:
            days += 1
    return max(0, days)


def _reason_from_status(status: dict[str, Any]) -> str:
    return str(status.get("reason") or "OHLCV refresh failed")


def _diag(row: dict[str, Any], status: str) -> dict[str, Any]:
    return {
        "ticker": row.get("ticker"),
        "status": status,
        "quote_status": row.get("quote_status"),
        "quote_provider": row.get("quote_provider"),
        "ohlcv_status": row.get("ohlcv_freshness_status"),
        "ohlcv_provider": row.get("ohlcv_provider"),
        "ohlcv_last_bar_date": row.get("ohlcv_last_bar_date"),
        "ohlcv_age_trading_days": row.get("ohlcv_age_trading_days"),
        "bar_count": row.get("ohlcv_bar_count"),
        "reason": row.get("setup_unavailable_reason"),
        "warnings": row.get("warnings", []),
    }


def _render_ohlcv_html(payload: dict[str, Any]) -> str:
    rows = "".join(
        "<tr>"
        f"<td>{html.escape(str(row.get('ticker') or ''))}</td>"
        f"<td>{html.escape(str(row.get('status') or ''))}</td>"
        f"<td>{html.escape(str(row.get('ohlcv_provider') or ''))}</td>"
        f"<td>{html.escape(str(row.get('ohlcv_last_bar_date') or ''))}</td>"
        f"<td>{html.escape(str(row.get('bar_count') or ''))}</td>"
        f"<td>{html.escape(str(row.get('reason') or ''))}</td>"
        "</tr>"
        for row in payload.get("diagnostics", [])
    )
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Earnings OHLCV Refresh</title>"
        "<style>body{font-family:Arial,sans-serif;margin:28px;color:#111827}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left}</style></head>"
        "<body><h1>Qavorel Earnings OHLCV Refresh</h1>"
        f"<p>Attempted: {payload.get('ohlcv_refresh_attempted')} | Succeeded: {payload.get('ohlcv_refresh_succeeded')} | Failed: {payload.get('ohlcv_refresh_failed')}</p>"
        "<table><thead><tr><th>Ticker</th><th>Status</th><th>Provider</th><th>Last Bar</th><th>Bars</th><th>Reason</th></tr></thead>"
        f"<tbody>{rows}</tbody></table></body></html>"
    )


def _num(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        number = float(value)
    except (TypeError, ValueError):
        return None
    return None if number != number else number


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
