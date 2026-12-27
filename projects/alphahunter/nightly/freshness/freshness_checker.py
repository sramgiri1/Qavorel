"""Local file and candidate freshness checks."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import resolve_path
from .freshness_types import CandidateFreshness, FreshnessFileStatus

QUOTE_TIMESTAMP_KEYS = (
    "quote_timestamp",
    "quote_fetched_at",
    "final_quote_fetched_at",
    "price_as_of",
    "price_timestamp",
    "fetched_at",
    "as_of",
    "last_updated_at",
)


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def check_freshness(config: dict[str, Any]) -> dict[str, Any]:
    generated_at = utc_now()
    warnings: list[str] = []
    thresholds = config.get("thresholds", {})
    price_max_age_hours = float(thresholds.get("price_max_age_hours", thresholds.get("reports_max_age_hours", 24)))
    run_level = []
    for key, path_value in config.get("input_files", {}).items():
        threshold = _threshold_for_key(key, thresholds)
        status = _file_status(key, path_value, threshold)
        run_level.append(status.to_dict())
        if not status.exists:
            warnings.append(f"missing freshness input: {key}")
        elif status.status == "stale":
            warnings.append(f"stale freshness input: {key}")

    provider_validation = next((item for item in run_level if item["label"] == "latest_provider_validation_json"), {})
    news_report = next((item for item in run_level if item["label"] == "latest_news_report_md"), {})
    latest_report = next((item for item in run_level if item["label"] == "latest_report_json"), {})
    report_payload = _read_json(config.get("input_files", {}).get("latest_report_json"))
    report_quotes = _index_report_quotes(report_payload)
    signals_path = config.get("input_files", {}).get("latest_directional_signals_json")
    signal_payload = _read_json(signals_path)
    candidate_rows = signal_payload.get("signals", []) if isinstance(signal_payload, dict) else []
    candidate_freshness = []
    for row in candidate_rows if isinstance(candidate_rows, list) else []:
        if not isinstance(row, dict) or not row.get("ticker"):
            continue
        ticker = str(row.get("ticker")).upper()
        quote_timestamp = _candidate_quote_timestamp(row, report_quotes.get(ticker) or {})
        quote_age_hours = _age_hours(quote_timestamp) if quote_timestamp else None
        critical_flags = []
        optional_stale_flags = []
        optional_unknown_flags = []
        price_stale = False
        if quote_timestamp and quote_age_hours is not None and quote_age_hours > price_max_age_hours:
            price_stale = True
            critical_flags.append("candidate_quote_stale")
        elif not quote_timestamp:
            if latest_report.get("status") == "stale":
                price_stale = True
                critical_flags.append("price_or_scanner_report_stale")
            elif latest_report.get("exists") and latest_report.get("age_hours") is not None and float(latest_report.get("age_hours") or 0) > price_max_age_hours:
                price_stale = True
                critical_flags.append("price_or_scanner_report_stale")
        elif latest_report.get("status") == "stale" and (quote_age_hours or 0) > price_max_age_hours:
            price_stale = True
            critical_flags.append("price_or_scanner_report_stale")
        if provider_validation.get("status") == "stale":
            critical_flags.append("provider_validation_stale")
        elif not provider_validation.get("exists"):
            critical_flags.append("provider_validation_unknown")
        if news_report.get("status") == "stale":
            optional_stale_flags.append("news_stale")
        elif not news_report.get("exists"):
            optional_unknown_flags.append("news_unknown")
        row_payload = (
            CandidateFreshness(
                ticker=ticker,
                price_stale=price_stale or "price_or_scanner_report_stale" in critical_flags or "candidate_quote_stale" in critical_flags,
                fundamentals_stale="provider_validation_stale" in critical_flags,
                news_stale="news_stale" in optional_stale_flags,
                provider_validation_stale="provider_validation_stale" in critical_flags,
                stale_critical_data=bool(critical_flags),
                stale_noncritical_data=bool(optional_stale_flags),
                stale_flags=critical_flags + optional_stale_flags,
            ).to_dict()
        )
        row_payload["critical_stale_flags"] = critical_flags
        row_payload["optional_stale_flags"] = optional_stale_flags
        row_payload["optional_unknown_flags"] = optional_unknown_flags
        row_payload["news_unknown"] = "news_unknown" in optional_unknown_flags
        row_payload["quote_timestamp"] = quote_timestamp
        row_payload["quote_age_hours"] = None if quote_age_hours is None else round(quote_age_hours, 4)
        row_payload["price_max_age_hours"] = price_max_age_hours
        candidate_freshness.append(row_payload)

    stale_count = sum(1 for item in run_level if item["status"] == "stale")
    missing_count = sum(1 for item in run_level if not item["exists"])
    candidate_stale_count = sum(1 for item in candidate_freshness if item.get("stale_flags"))
    critical_stale_count = sum(1 for item in candidate_freshness if item.get("critical_stale_flags"))
    optional_unknown_count = sum(1 for item in candidate_freshness if item.get("optional_unknown_flags"))
    stale_news_count = sum(1 for item in candidate_freshness if item.get("news_stale"))
    news_unknown_count = sum(1 for item in candidate_freshness if item.get("news_unknown"))
    stale_fundamentals_count = sum(1 for item in candidate_freshness if item.get("fundamentals_stale"))
    stale_price_count = sum(1 for item in candidate_freshness if item.get("price_stale"))
    freshness_status = "fresh"
    if missing_count:
        freshness_status = "partial"
    if stale_count or stale_price_count:
        freshness_status = "stale"
    return {
        "generated_at": generated_at,
        "freshness_name": config.get("freshness_name", "qavorel_m16b_data_freshness"),
        "enabled": True,
        "local_only_mode": True,
        "provider_calls_allowed": False,
        "provider_calls_made": 0,
        "fmp_calls_avoided": True,
        "run_level": run_level,
        "candidate_freshness": candidate_freshness,
        "summary": {
            "generated_at": generated_at,
            "freshness_status": freshness_status,
            "critical_data_status": "stale" if critical_stale_count else "fresh",
            "optional_data_status": "unknown" if optional_unknown_count else ("stale" if stale_news_count else "fresh"),
            "price_data_status": "stale" if stale_price_count else _status_or_unknown(latest_report),
            "fundamentals_status": _status_or_unknown(provider_validation),
            "news_status": _status_or_unknown(news_report),
            "provider_validation_status": _status_or_unknown(provider_validation),
            "price_max_age_hours": price_max_age_hours,
            "fmp_mode": "local outputs only",
            "stale_file_count": stale_count,
            "missing_file_count": missing_count,
            "stale_candidate_count": candidate_stale_count,
            "critical_stale_candidate_count": critical_stale_count,
            "optional_unknown_candidate_count": optional_unknown_count,
            "news_unknown_candidate_count": news_unknown_count,
            "stale_news_count": stale_news_count,
            "stale_fundamentals_count": stale_fundamentals_count,
            "stale_price_count": stale_price_count,
            "candidate_freshness": candidate_freshness,
            "warnings": warnings,
            "errors": [],
        },
        "warnings": warnings,
        "errors": [],
    }


def _file_status(label: str, path_value: Any, max_age_hours: float) -> FreshnessFileStatus:
    path = resolve_path(path_value)
    if not path.exists():
        return FreshnessFileStatus(label=label, path=str(path), exists=False, status="missing", severity="failed")
    modified = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
    now = datetime.now(timezone.utc)
    age_hours = (now - modified).total_seconds() / 3600
    status = "fresh" if age_hours <= max_age_hours else "stale"
    return FreshnessFileStatus(
        label=label,
        path=str(path),
        exists=True,
        modified_at=modified.replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        age_hours=round(age_hours, 2),
        status=status,
        severity="ok" if status == "fresh" else "warning",
    )


def _threshold_for_key(key: str, thresholds: dict[str, Any]) -> float:
    if "provider_validation" in key:
        return float(thresholds.get("provider_validation_max_age_hours", 24))
    if "news" in key:
        return float(thresholds.get("news_max_age_hours", 48))
    if "report" in key:
        return float(thresholds.get("price_max_age_hours", thresholds.get("reports_max_age_hours", 24)))
    if "digest" in key or "alerts" in key or "triage" in key or "backtest" in key or "signals" in key:
        return float(thresholds.get("reports_max_age_hours", 24))
    return 24.0


def _status_or_unknown(status: dict[str, Any]) -> str:
    if not status:
        return "unknown"
    if not status.get("exists"):
        return "unknown"
    return str(status.get("status") or "unknown")


def _read_json(path_value: Any) -> Any:
    if not path_value:
        return {}
    path = resolve_path(path_value)
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def _index_report_quotes(payload: Any) -> dict[str, dict[str, Any]]:
    indexed: dict[str, dict[str, Any]] = {}
    if not isinstance(payload, dict):
        return indexed
    for key in ("candidates", "picks", "top_picks", "rows", "signals", "items"):
        rows = payload.get(key)
        if not isinstance(rows, list):
            continue
        for row in rows:
            if isinstance(row, dict) and row.get("ticker"):
                indexed[str(row.get("ticker")).upper()] = row
    return indexed


def _candidate_quote_timestamp(signal_row: dict[str, Any], report_row: dict[str, Any]) -> str | None:
    for source in (signal_row, report_row):
        for key in QUOTE_TIMESTAMP_KEYS:
            value = source.get(key)
            if value:
                return str(value)
        nested = source.get("quote") if isinstance(source.get("quote"), dict) else {}
        for key in QUOTE_TIMESTAMP_KEYS:
            value = nested.get(key)
            if value:
                return str(value)
    return None


def _age_hours(timestamp: str | None) -> float | None:
    parsed = _parse_timestamp(timestamp)
    if parsed is None:
        return None
    return (datetime.now(timezone.utc) - parsed).total_seconds() / 3600


def _parse_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        parsed = datetime.fromisoformat(text)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except ValueError:
        try:
            return datetime.fromtimestamp(float(text), tz=timezone.utc)
        except (TypeError, ValueError, OSError):
            return None
