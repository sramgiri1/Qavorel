"""Core scanner orchestration for the AlphaHunter nightly MVP."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
from typing import Any

try:
    from .brain.brain_config import brain_enabled, load_brain_config
    from .brain.brain_v2 import apply_brain_v2, write_brain_outputs
    from .brain.score_history import load_previous_state, reset_state, write_history_and_state
    from .brain.watchlist_state import update_watchlist_state
    from .config import output_dir
    from .data_fetcher import DataFetchError, ProviderRouterDataFetcher
    from .report import DISCLAIMER, write_reports
    from .risk import build_risk_flags
    from .scoring import score_candidate
    from .tailwinds import match_tailwind
    from .types import ScoredCandidate, ScannerResult, TickerFailure
    from .universe_loader import load_universe
except ImportError:  # pragma: no cover - direct script fallback
    from brain.brain_config import brain_enabled, load_brain_config
    from brain.brain_v2 import apply_brain_v2, write_brain_outputs
    from brain.score_history import load_previous_state, reset_state, write_history_and_state
    from brain.watchlist_state import update_watchlist_state
    from config import output_dir
    from data_fetcher import DataFetchError, ProviderRouterDataFetcher
    from report import DISCLAIMER, write_reports
    from risk import build_risk_flags
    from scoring import score_candidate
    from tailwinds import match_tailwind
    from types import ScoredCandidate, ScannerResult, TickerFailure
    from universe_loader import load_universe


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class NightlyScanner:
    def __init__(
        self,
        config: dict[str, Any],
        data_fetcher: Any | None = None,
        *,
        provider_config_path: str | None = None,
        forced_provider: str | None = None,
        no_cache: bool = False,
        refresh_cache: bool = False,
        brain_config_path: str | None = None,
        disable_brain_v2: bool = False,
        no_history: bool = False,
        reset_state_requested: bool = False,
        provider_mode: str | None = None,
        provider_timeout_seconds: int | None = None,
        max_fmp_calls: int | None = None,
        progress: bool = False,
        verbose_provider: bool = False,
    ) -> None:
        self.config = config
        provider_config = provider_config_path or config.get("provider_config_file")
        self.output_dir = output_dir(self.config)
        self.heartbeat_path = self.output_dir / "scanner_heartbeat.json"
        self.data_fetcher = data_fetcher or ProviderRouterDataFetcher(
            provider_config,
            forced_provider=forced_provider,
            no_cache=no_cache,
            refresh_cache=refresh_cache,
            provider_mode=provider_mode,
            request_timeout_seconds=provider_timeout_seconds,
            max_fmp_calls=max_fmp_calls,
            progress=progress,
            verbose_provider=verbose_provider,
            heartbeat_path=str(self.heartbeat_path),
        )
        self.brain_config = load_brain_config(brain_config_path or config.get("brain_config_file"))
        self.disable_brain_v2 = disable_brain_v2
        self.no_history = no_history
        self.reset_state_requested = reset_state_requested
        self.provider_mode = provider_mode
        self.progress = progress

    def run(self) -> ScannerResult:
        generated_at = utc_now()
        self._heartbeat("loading_universe")
        universe = load_universe(self.config["universe_file"], self.config.get("max_tickers_per_run"))
        if hasattr(self.data_fetcher, "router"):
            self.data_fetcher.router.total_tickers = len(universe)
        scored: list[dict[str, Any]] = []
        filtered_out: list[dict[str, Any]] = []
        failures: list[dict[str, Any]] = []

        for index, item in enumerate(universe, start=1):
            try:
                self._heartbeat("provider_fetch", current_ticker=item.ticker, completed_tickers=index - 1, total_tickers=len(universe))
                stock_data = self.data_fetcher.fetch(item.ticker, self.config["price_history_period"])
                self._heartbeat("scoring_candidates", current_ticker=item.ticker, completed_tickers=index - 1, total_tickers=len(universe))
                signals = calculate_signals(stock_data.to_dict())
                tailwind = match_tailwind({**stock_data.info, "description": stock_data.info.get("description")})
                risk_flags, missing_data, risk_penalty, confidence = build_risk_flags(signals, self.config, stock_data.warnings)
                data_quality = signals.get("data_quality") or {}
                if isinstance(data_quality.get("quality_score"), (int, float)):
                    confidence = max(0.0, min(1.0, confidence + float(data_quality.get("confidence_adjustment", data_quality["quality_score"] - 1.0))))
                missing_data = sorted(set(missing_data + signals.get("provider_missing_fields", [])))
                filter_failures = apply_filters(signals, self.config)
                breakdown = score_candidate(signals, tailwind, risk_penalty, confidence, self.config)
                reasons = build_reasons(signals, breakdown, tailwind, risk_flags, missing_data)
                candidate = ScoredCandidate(
                    ticker=item.ticker,
                    company_name=stock_data.company_name or item.name_optional or item.ticker,
                    score=breakdown["final_score"],
                    confidence=breakdown["confidence"],
                    passed_filters=not filter_failures,
                    filter_failures=filter_failures,
                    signals=signals,
                    score_breakdown=breakdown,
                    risk_flags=risk_flags,
                    missing_data=missing_data,
                    tailwind=tailwind,
                    reasons=reasons,
                ).to_dict()
                if filter_failures:
                    filtered_out.append(candidate)
                else:
                    scored.append(candidate)
            except Exception as exc:
                failure = TickerFailure(
                    ticker=item.ticker,
                    error_type=type(exc).__name__,
                    error_message=str(exc),
                    stage="fetch_or_scan",
                    timestamp=utc_now(),
                ).to_dict()
                failures.append(failure)
                if not self.config.get("continue_on_ticker_error", True):
                    raise
            self._heartbeat("provider_fetch", current_ticker=item.ticker, completed_tickers=index, total_tickers=len(universe))

        if not scored and len(failures) == len(universe):
            raise RuntimeError("all tickers failed; check yfinance installation, internet access, or universe input")

        self._heartbeat("scoring_candidates", completed_tickers=len(universe), total_tickers=len(universe))
        scored_sorted = sorted(scored, key=lambda candidate: (candidate["score"], candidate["confidence"]), reverse=True)
        top_n = int(self.config.get("top_n", 25))
        brain_summary = {}
        brain_paths = {}
        history_paths = {}
        if self.reset_state_requested:
            reset_state(self.brain_config)
        if not self.disable_brain_v2 and brain_enabled(self.config, self.brain_config):
            previous_state = {} if self.no_history else load_previous_state(self.brain_config)
            scored_sorted, brain_summary = apply_brain_v2(scored_sorted, self.brain_config, self.config, previous_state, generated_at)
            top_n = int(self.brain_config.get("top_n", top_n))
            if self.config.get("write_history", True) and not self.no_history:
                history_paths = write_history_and_state(scored_sorted, generated_at, self.brain_config)
                watchlist_path = update_watchlist_state(scored_sorted, self.brain_config, generated_at, top_n)
                history_paths["watchlist_state"] = watchlist_path
            brain_paths = write_brain_outputs(scored_sorted, brain_summary, output_dir(self.config), top_n)
        top_25 = scored_sorted[:top_n]
        provider_summary = {}
        provider_paths = {}
        if self.config.get("write_provider_logs", True) and hasattr(self.data_fetcher, "write_provider_logs"):
            self._heartbeat("building_reports", completed_tickers=len(universe), total_tickers=len(universe))
            provider_paths = self.data_fetcher.write_provider_logs(str(output_dir(self.config)))
            if hasattr(self.data_fetcher, "router"):
                provider_summary = self.data_fetcher.router.summary().to_dict()
        result = ScannerResult(
            generated_at=generated_at,
            config_used={k: v for k, v in self.config.items() if not k.startswith("_")},
            tickers_loaded=len(universe),
            tickers_scanned=len(scored) + len(filtered_out),
            passed_filters=len(scored),
            failed_filters=len(filtered_out),
            failures=failures,
            filtered_out=filtered_out,
            all_scored_candidates=scored_sorted,
            top_25=top_25,
            output_paths={},
            disclaimer=DISCLAIMER,
            provider_summary=provider_summary,
            brain_v2_summary=brain_summary,
        )
        paths = write_reports(result, output_dir(self.config))
        paths.update(provider_paths)
        paths.update(brain_paths)
        paths.update(history_paths)
        result.output_paths = {key: str(value) for key, value in paths.items()}
        self._heartbeat("completed", completed_tickers=len(universe), total_tickers=len(universe), status="completed")
        return result

    def _heartbeat(
        self,
        stage: str,
        *,
        current_ticker: str | None = None,
        completed_tickers: int | None = None,
        total_tickers: int | None = None,
        status: str = "running",
    ) -> None:
        self.heartbeat_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "status": status,
            "current_stage": stage,
            "current_ticker": current_ticker,
            "completed_tickers": completed_tickers,
            "total_tickers": total_tickers,
            "provider_mode": self.provider_mode or self.config.get("provider_mode"),
            "heartbeat_at": utc_now(),
            "pid": os.getpid(),
        }
        self.heartbeat_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def calculate_signals(stock_data: dict[str, Any]) -> dict[str, Any]:
    history = sorted(stock_data.get("price_history", []), key=lambda row: row.get("date", ""))
    closes = [_price(row) for row in history if _price(row) is not None]
    volumes = [row.get("volume") for row in history if isinstance(row.get("volume"), (int, float))]
    latest_price = closes[-1] if closes else None
    latest_volume = volumes[-1] if volumes else None
    avg_volume_30 = _average(volumes[-30:])
    avg_volume_90 = _average(volumes[-90:])
    dollar_volumes = [(_price(row) or 0) * row.get("volume", 0) for row in history if _price(row) is not None and isinstance(row.get("volume"), (int, float))]
    avg_dollar_30 = _average(dollar_volumes[-30:])
    avg_dollar_90 = _average(dollar_volumes[-90:])
    high_52w = max(closes[-252:]) if closes else None
    low_52w = min(closes[-252:]) if closes else None
    info = stock_data.get("info", {})
    signals = {
        "latest_price": latest_price,
        "latest_price_date": history[-1].get("date") if history else None,
        "market_cap": info.get("market_cap"),
        "average_volume_30d": avg_volume_30,
        "average_dollar_volume_30d": avg_dollar_30,
        "price_return_1m": _return(closes, 21),
        "price_return_3m": _return(closes, 63),
        "price_return_6m": _return(closes, 126),
        "price_return_12m": _return(closes, 252),
        "sma_50": _average(closes[-50:]) if len(closes) >= 50 else None,
        "sma_200": _average(closes[-200:]) if len(closes) >= 200 else None,
        "price_above_50dma": None,
        "price_above_200dma": None,
        "distance_from_52_week_high": _distance(latest_price, high_52w),
        "distance_from_52_week_low": _distance(latest_price, low_52w),
        "relative_volume_30d": _safe_divide(latest_volume, avg_volume_30),
        "relative_volume_90d": _safe_divide(latest_volume, avg_volume_90),
        "dollar_volume_change_30d_vs_90d": (_safe_divide(avg_dollar_30, avg_dollar_90) - 1) if _safe_divide(avg_dollar_30, avg_dollar_90) is not None else None,
        "revenue_growth": info.get("revenue_growth"),
        "earnings_growth": info.get("earnings_growth"),
        "gross_margin": info.get("gross_margin"),
        "operating_margin": info.get("operating_margin"),
        "free_cash_flow": info.get("free_cash_flow"),
        "free_cash_flow_ttm": info.get("free_cash_flow_ttm"),
        "debt_to_equity": info.get("debt_to_equity"),
        "profit_margin": info.get("profit_margin"),
        "return_on_equity": info.get("return_on_equity"),
        "revenue_ttm": info.get("revenue_ttm"),
        "earnings_date": info.get("earnings_date"),
        "sector": info.get("sector"),
        "industry": info.get("industry"),
        "price_history_days": len(closes),
        "provider_sources": info.get("provider_sources", {}),
        "field_sources": info.get("field_sources", {}),
        "formulas_used": info.get("formulas_used", {}),
        "data_quality": info.get("data_quality", {}),
        "provider_quality_score": info.get("provider_quality_score") or (info.get("data_quality") or {}).get("quality_score"),
        "provider_quality_band": info.get("provider_quality_band") or (info.get("data_quality") or {}).get("quality_band"),
        "provider_warnings": info.get("provider_warnings", []),
        "provider_conflicts": info.get("provider_conflicts") or (info.get("data_quality") or {}).get("provider_conflicts", []),
        "provider_missing_fields": info.get("provider_missing_fields", []),
        "primary_provider": info.get("primary_provider"),
        "upcoming_earnings_date": info.get("upcoming_earnings_date") or info.get("earnings_date"),
        "last_earnings_date": info.get("last_earnings_date"),
        "recent_news": info.get("recent_news", []),
        "analyst_events": info.get("analyst_events", []),
    }
    if latest_price is not None and signals["sma_50"] is not None:
        signals["price_above_50dma"] = latest_price > signals["sma_50"]
    if latest_price is not None and signals["sma_200"] is not None:
        signals["price_above_200dma"] = latest_price > signals["sma_200"]
    return signals


def apply_filters(signals: dict[str, Any], config: dict[str, Any]) -> list[str]:
    failures = []
    if signals.get("latest_price") is None or signals["latest_price"] < config["min_price"]:
        failures.append("latest_price_below_min_or_missing")
    market_cap = signals.get("market_cap")
    if market_cap is not None:
        if market_cap < config["min_market_cap"]:
            failures.append("market_cap_below_min")
        if market_cap > config["max_market_cap"]:
            failures.append("market_cap_above_max")
    if signals.get("average_dollar_volume_30d") is None or signals["average_dollar_volume_30d"] < config["min_avg_dollar_volume_30d"]:
        failures.append("average_dollar_volume_30d_below_min_or_missing")
    if signals.get("price_history_days", 0) < 120:
        failures.append("insufficient_price_history")
    return failures


def build_reasons(signals: dict[str, Any], breakdown: dict[str, Any], tailwind: dict[str, Any], risk_flags: list[str], missing_data: list[str]) -> list[str]:
    reasons = [
        f"Scanner score {breakdown['final_score']} from growth {breakdown['growth_score']}, momentum {breakdown['momentum_score']}, volume {breakdown['volume_score']}, quality {breakdown['quality_score']}, and tailwind {breakdown['tailwind_score']}.",
    ]
    if signals.get("price_above_50dma"):
        reasons.append("Price is above the 50-day moving average.")
    if signals.get("price_above_200dma"):
        reasons.append("Price is above the 200-day moving average.")
    if tailwind.get("category") != "none_or_unknown":
        reasons.append(f"Tailwind match: {tailwind['category']} via {', '.join(tailwind.get('matched_keywords', []))}.")
    if risk_flags:
        reasons.append(f"Risk flags: {', '.join(risk_flags)}.")
    if missing_data:
        reasons.append(f"Missing data: {', '.join(missing_data)}.")
    return reasons


def _price(row: dict[str, Any]) -> float | None:
    value = row.get("adjusted_close")
    if value is None:
        value = row.get("close")
    return value if isinstance(value, (int, float)) else None


def _average(values: list[Any]) -> float | None:
    numbers = [float(value) for value in values if isinstance(value, (int, float))]
    return sum(numbers) / len(numbers) if numbers else None


def _return(closes: list[float], days: int) -> float | None:
    if len(closes) <= days or closes[-days - 1] == 0:
        return None
    return closes[-1] / closes[-days - 1] - 1


def _distance(latest: float | None, anchor: float | None) -> float | None:
    if latest is None or anchor in (None, 0):
        return None
    return latest / anchor - 1


def _safe_divide(numerator: Any, denominator: Any) -> float | None:
    if not isinstance(numerator, (int, float)) or not isinstance(denominator, (int, float)) or denominator == 0:
        return None
    return numerator / denominator
