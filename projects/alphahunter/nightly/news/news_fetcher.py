"""Fetch recent news for high-priority AlphaHunter candidates."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import resolve_path
from ..providers.env_loader import env_status, load_provider_env
from ..providers.fmp_client import FMPClient
from .news_normalizer import normalize_news_items
from .news_types import NormalizedNewsItem


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def collect_news_tickers(config: dict[str, Any], warnings: list[str] | None = None) -> tuple[list[str], dict[str, dict[str, Any]]]:
    warnings = warnings if warnings is not None else []
    inputs = config.get("input_files", {})
    contexts: dict[str, dict[str, Any]] = {}
    for key in ("brain_v2_top_25_json", "top_25_json"):
        rows = _read_json(inputs.get(key), [], warnings)
        if isinstance(rows, list):
            for index, record in enumerate(rows, start=1):
                ticker = str(record.get("ticker", "")).upper().strip() if isinstance(record, dict) else ""
                if ticker:
                    contexts.setdefault(ticker, _candidate_context(record, index, key))
        if contexts:
            break
    review_queue = _read_json(inputs.get("review_queue_json"), [], warnings)
    if isinstance(review_queue, list):
        for record in review_queue:
            if not isinstance(record, dict):
                continue
            ticker = str(record.get("ticker", "")).upper().strip()
            if ticker:
                context = contexts.setdefault(ticker, {"ticker": ticker, "company_name": record.get("company_name") or ticker})
                context["review_queue_priority"] = record.get("priority_score")
                context.setdefault("source_paths", {})["review_queue_json"] = inputs.get("review_queue_json", "")
    alerts = _read_json(inputs.get("alerts_json"), {}, warnings)
    alert_rows = alerts.get("alerts", []) if isinstance(alerts, dict) else []
    if isinstance(alert_rows, list):
        for record in alert_rows:
            if not isinstance(record, dict) or record.get("severity") not in {"critical", "important"}:
                continue
            ticker = str(record.get("ticker", "")).upper().strip()
            if ticker:
                context = contexts.setdefault(ticker, {"ticker": ticker, "company_name": record.get("company_name") or ticker})
                context.setdefault("alert_types", []).append(record.get("alert_type"))
                context.setdefault("source_paths", {})["alerts_json"] = inputs.get("alerts_json", "")
    max_tickers = int(config.get("limits", {}).get("max_tickers", 50))
    return list(contexts)[:max_tickers], contexts


def fetch_news_for_tickers(
    tickers: list[str],
    config: dict[str, Any],
    *,
    client: Any | None = None,
    fetched_at: str | None = None,
    warnings: list[str] | None = None,
    errors: list[str] | None = None,
) -> tuple[list[NormalizedNewsItem], dict[str, Any]]:
    warnings = warnings if warnings is not None else []
    errors = errors if errors is not None else []
    fetched_at = fetched_at or utc_now()
    provider_status = {"providers_attempted": [], "providers_used": [], "failures": [], "fmp_key_status": "missing"}
    max_news = int(config.get("limits", {}).get("max_news_per_ticker", 15))
    news_items: list[NormalizedNewsItem] = []
    if not tickers:
        return news_items, provider_status

    load_provider_env()
    provider_status["fmp_key_status"] = env_status("ALPHAHUNTER_FMP_API_KEY")
    provider_priority = [str(provider).lower() for provider in config.get("provider_priority", ["fmp", "finnhub"])]
    if "fmp" not in provider_priority:
        warnings.append("FMP news provider disabled by provider_priority")
        return news_items, provider_status
    provider_status["providers_attempted"].append("fmp")
    if client is None:
        if provider_status["fmp_key_status"] != "present":
            warnings.append("FMP key missing; news unavailable for this run")
            return news_items, provider_status
        client = _fmp_client_from_config(config)

    for ticker in tickers:
        try:
            response = client.get_stock_news(ticker, limit=max_news)
            success = getattr(response, "success", getattr(response, "ok", True))
            if not success:
                message = getattr(response, "error_message_sanitized", None) or getattr(response, "error_message", None) or getattr(response, "status", "provider_error")
                provider_status["failures"].append({"ticker": ticker, "provider": "fmp", "error": str(message)})
                errors.append(f"news fetch failed for {ticker}: {message}")
                continue
            data = getattr(response, "data", response)
            if isinstance(data, dict):
                data = data.get("data") or data.get("news") or []
            if not isinstance(data, list):
                data = []
            if data:
                if "fmp" not in provider_status["providers_used"]:
                    provider_status["providers_used"].append("fmp")
                news_items.extend(normalize_news_items(ticker, data[:max_news], source_provider="fmp", source_endpoint="stock_news", fetched_at=fetched_at))
        except Exception as exc:
            provider_status["failures"].append({"ticker": ticker, "provider": "fmp", "error": type(exc).__name__})
            errors.append(f"news fetch failed for {ticker}: {type(exc).__name__}")
    provider_status["provider_failure_count"] = len(provider_status["failures"])
    return news_items, provider_status


def _fmp_client_from_config(config: dict[str, Any]) -> FMPClient:
    provider_config_path = config.get("input_files", {}).get("provider_config_file")
    provider_config = _read_json(provider_config_path, {}, [])
    fmp_config = dict((provider_config.get("enabled_providers") or {}).get("fmp") or {})
    fmp_config["cache"] = provider_config.get("cache", {})
    fmp_config["timeouts"] = provider_config.get("timeouts", {})
    fmp_config["retry"] = provider_config.get("retry", {})
    return FMPClient(fmp_config)


def _candidate_context(record: dict[str, Any], index: int, source_key: str) -> dict[str, Any]:
    brain = record.get("brain_v2") or {}
    flags = brain.get("flags") or {}
    signals = record.get("signals") or {}
    return {
        "ticker": str(record.get("ticker", "")).upper(),
        "company_name": record.get("company_name") or record.get("name") or record.get("ticker"),
        "rank": brain.get("brain_v2_rank") or record.get("rank") or index,
        "brain_v2_score": brain.get("brain_v2_score") or record.get("brain_v2_score") or record.get("score"),
        "relative_volume_30d": signals.get("relative_volume_30d") or record.get("relative_volume_30d"),
        "volume_confirmation": bool((flags.get("volume") or {}).get("relative_volume_high") or (signals.get("relative_volume_30d") or 0) >= 1.5),
        "breakout_confirmation": bool((flags.get("breakout") or {}).get("fresh_breakout_candidate") or (flags.get("breakout") or {}).get("strong_breakout_candidate")),
        "source_paths": {source_key: source_key},
    }


def _read_json(path_value: str | Path | None, default: Any, warnings: list[str]) -> Any:
    if not path_value:
        return default
    path = resolve_path(path_value)
    if not path.exists():
        warnings.append(f"missing optional news input: {path}")
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        warnings.append(f"invalid news input json: {path}")
        return default
