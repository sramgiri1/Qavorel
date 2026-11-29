"""Provider enrichment for M9 universe management."""

from __future__ import annotations

from typing import Any

from ..providers.provider_router import ProviderRouter
from .universe_sources import normalize_ticker


def enrich_candidates(config: dict[str, Any], candidates: list[dict[str, Any]], provider_router: Any | None = None, mock_data: dict[str, dict[str, Any]] | None = None) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    enrichment_config = config.get("enrichment", {})
    max_symbols = int(enrichment_config.get("max_symbols_to_enrich", len(candidates)))
    enabled = bool(enrichment_config.get("enabled", True))
    router = provider_router
    failures: list[dict[str, Any]] = []
    enriched: list[dict[str, Any]] = []
    if enabled and router is None and mock_data is None and enrichment_config.get("use_provider_router", True):
        router = ProviderRouter(config.get("provider_config_file"))
    for candidate in candidates[:max_symbols]:
        ticker = normalize_ticker(candidate.get("normalized_ticker") or candidate.get("ticker", ""))
        base = {
            "ticker": ticker,
            "company_name": candidate.get("company_name") or ticker,
            "exchange": None,
            "sector": None,
            "industry": None,
            "security_type": None,
            "latest_price": None,
            "market_cap": None,
            "average_dollar_volume_30d": None,
            "price_history_days": None,
            "provider_quality_score": None,
            "provider_quality_band": None,
            "provider_sources": {},
            "missing_fields": [],
            "warnings": [],
            "errors": [],
            "source": candidate.get("source", ""),
            "notes": candidate.get("notes", ""),
            "manually_included": bool(candidate.get("manually_included")),
            "manually_excluded": bool(candidate.get("manually_excluded")),
            "persistent_exclusion": bool(candidate.get("persistent_exclusion")),
        }
        if not enabled:
            enriched.append(base)
            continue
        try:
            data = mock_data.get(ticker) if mock_data is not None else None
            if data is None and router is not None:
                fetched = router.fetch_ticker(ticker, "1y")
                data = _from_ticker_data(fetched)
            if data is None:
                data = {}
            enriched.append(_merge(base, data))
        except Exception as exc:
            failure = {"ticker": ticker, "error_type": type(exc).__name__, "error_message": str(exc)}
            failures.append(failure)
            base["errors"] = [failure["error_message"]]
            base["warnings"] = ["provider_enrichment_failed"]
            enriched.append(base)
            if not enrichment_config.get("continue_on_ticker_error", True):
                raise
    return enriched, failures


def _from_ticker_data(data: Any) -> dict[str, Any]:
    history = list(getattr(data, "price_history", []) or [])
    prices = [row.get("adjusted_close", row.get("close")) for row in history if isinstance(row.get("adjusted_close", row.get("close")), (int, float))]
    volumes = [row.get("volume") for row in history if isinstance(row.get("volume"), (int, float))]
    avg_dollar_30 = None
    if prices and volumes:
        pairs = list(zip(prices[-30:], volumes[-30:]))
        if pairs:
            avg_dollar_30 = sum(price * volume for price, volume in pairs) / len(pairs)
    quality = getattr(data, "data_quality", {}) or {}
    sources = getattr(data, "provider_sources", {}) or {}
    return {
        "company_name": getattr(data, "company_name", None),
        "exchange": getattr(data, "exchange", None),
        "sector": getattr(data, "sector", None),
        "industry": getattr(data, "industry", None),
        "security_type": getattr(data, "security_type", None),
        "latest_price": getattr(data, "latest_price", None) or (prices[-1] if prices else None),
        "market_cap": getattr(data, "market_cap", None),
        "average_dollar_volume_30d": avg_dollar_30,
        "price_history_days": len(prices),
        "provider_quality_score": quality.get("quality_score"),
        "provider_quality_band": quality.get("quality_band"),
        "provider_sources": sources,
        "missing_fields": getattr(data, "missing_fields", []) or [],
        "warnings": getattr(data, "warnings", []) or [],
        "errors": getattr(data, "errors", []) or [],
    }


def _merge(base: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in data.items():
        if value not in (None, ""):
            merged[key] = value
    if not merged.get("company_name"):
        merged["company_name"] = merged["ticker"]
    return merged

