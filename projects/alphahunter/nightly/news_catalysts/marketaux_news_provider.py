"""Marketaux news provider adapter for Qavorel catalyst gating."""

from __future__ import annotations

import html
import json
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError

from projects.alphahunter.nightly.providers.env_loader import get_env

from .news_classifier import classify_event
from .news_types import NewsCatalystEvent, utc_now


OUTPUT_DIR = Path("projects/alphahunter/output/nightly/news_catalysts/marketaux")
ROOT_OUTPUT_DIR = Path("projects/alphahunter/output/nightly/news_catalysts")
PROVIDER_STATUS_JSON = OUTPUT_DIR / "latest_marketaux_provider_status.json"
PROVIDER_STATUS_HTML = OUTPUT_DIR / "latest_marketaux_provider_status.html"
RAW_JSON = OUTPUT_DIR / "latest_marketaux_news_raw.json"
NORMALIZED_JSON = OUTPUT_DIR / "latest_marketaux_news_normalized.json"
DIAGNOSTICS_JSON = OUTPUT_DIR / "latest_marketaux_diagnostics.json"
DIAGNOSTICS_HTML = OUTPUT_DIR / "latest_marketaux_diagnostics.html"


class MarketauxNewsProvider:
    provider_name = "marketaux"
    base_url = "https://api.marketaux.com/v1/news/all"

    def __init__(self, provider_config: dict[str, Any] | None = None) -> None:
        provider_config = provider_config or {}
        self.api_key = resolve_marketaux_api_key(provider_config)
        runtime = provider_config.get("provider_runtime", {}) if isinstance(provider_config.get("provider_runtime"), dict) else {}
        marketaux_cfg = provider_config.get("marketaux_news", {}) if isinstance(provider_config.get("marketaux_news"), dict) else {}
        self.timeout = int(marketaux_cfg.get("timeout_seconds") or runtime.get("request_timeout_seconds", 10))
        self.language = str(marketaux_cfg.get("language") or "en")
        self.must_have_entities = bool(marketaux_cfg.get("must_have_entities", True))
        self.filter_entities = bool(marketaux_cfg.get("filter_entities", True))
        self.group_similar = bool(marketaux_cfg.get("group_similar", True))
        self.raw_rows: list[dict[str, Any]] = []
        self.normalized_rows: list[dict[str, Any]] = []
        self.status_rows: list[dict[str, Any]] = []

    @property
    def available(self) -> bool:
        return bool(self.api_key)

    def fetch(self, ticker: str, *, lookback_hours: int = 72, limit: int = 3) -> tuple[list[NewsCatalystEvent], dict[str, Any]]:
        ticker = ticker.upper().strip()
        start, end = _date_range_utc(lookback_hours)
        params: dict[str, Any] = {
            "api_token": self.api_key,
            "symbols": ticker,
            "language": self.language,
            "must_have_entities": str(self.must_have_entities).lower(),
            "filter_entities": str(self.filter_entities).lower(),
            "group_similar": str(self.group_similar).lower(),
            "published_after": start,
            "published_before": end,
            "limit": int(limit or 3),
        }
        safe_params = {**params, "api_token": "REDACTED"}
        safe_url = self.base_url + "?" + urllib.parse.urlencode(safe_params)
        diagnostics: dict[str, Any] = {
            "provider": self.provider_name,
            "ticker": ticker,
            "endpoint": safe_url,
            "from_utc": start,
            "to_utc": end,
            "limit": int(limit or 3),
        }
        if not self.api_key:
            diagnostics.update({"success": False, "provider_status": "not_configured", "error_type": "missing_api_key"})
            self._record(ticker, None, [], diagnostics)
            return [], diagnostics
        url = self.base_url + "?" + urllib.parse.urlencode(params)
        try:
            with urllib.request.urlopen(url, timeout=self.timeout) as response:
                status_code = getattr(response, "status", None) or getattr(response, "code", None)
                content_type = response.headers.get("content-type") if getattr(response, "headers", None) else ""
                body = response.read().decode("utf-8")
                data = json.loads(body)
        except HTTPError as exc:
            body = ""
            try:
                body = exc.read().decode("utf-8", errors="replace")
            except Exception:
                body = str(exc)
            data = _json_or_message(body)
            diagnostics.update(
                {
                    "success": False,
                    "provider_status": _http_status(exc.code, data),
                    "status_code": exc.code,
                    "error_type": "HTTPError",
                    "error_message": _safe_message(data, self.api_key),
                }
            )
            self._record(ticker, data, [], diagnostics)
            return [], diagnostics
        except TimeoutError as exc:
            diagnostics.update({"success": False, "provider_status": "timeout", "error_type": type(exc).__name__, "error_message": _safe_message(str(exc), self.api_key)})
            self._record(ticker, None, [], diagnostics)
            return [], diagnostics
        except URLError as exc:
            status = "timeout" if "timed out" in str(exc).lower() else "failed"
            diagnostics.update({"success": False, "provider_status": status, "error_type": type(exc).__name__, "error_message": _safe_message(str(exc), self.api_key)})
            self._record(ticker, None, [], diagnostics)
            return [], diagnostics
        except json.JSONDecodeError as exc:
            diagnostics.update({"success": False, "provider_status": "invalid_response", "error_type": type(exc).__name__, "error_message": "Marketaux response was not valid JSON."})
            self._record(ticker, None, [], diagnostics)
            return [], diagnostics
        except Exception as exc:
            diagnostics.update({"success": False, "provider_status": _exception_status(exc), "error_type": type(exc).__name__, "error_message": _safe_message(str(exc), self.api_key)})
            self._record(ticker, None, [], diagnostics)
            return [], diagnostics

        status = _status_from_payload(data)
        diagnostics.update({"success": status in {"succeeded", "no_results"}, "provider_status": status, "status_code": status_code, "content_type": content_type})
        if status not in {"succeeded", "no_results"}:
            diagnostics["error_message"] = _safe_message(data, self.api_key)
            self._record(ticker, data, [], diagnostics)
            return [], diagnostics
        events = normalize_marketaux_news(data, ticker, limit=limit)
        if not events:
            diagnostics["provider_status"] = "no_results"
        diagnostics["event_count"] = len(events)
        diagnostics["raw_event_count"] = len(data.get("data", [])) if isinstance(data, dict) else 0
        self._record(ticker, data, events, diagnostics)
        return events, diagnostics

    def _record(self, ticker: str, raw: Any, events: list[NewsCatalystEvent], diagnostics: dict[str, Any]) -> None:
        safe_diag = _redact_dict(diagnostics, self.api_key)
        safe_raw = _redact_value(raw, self.api_key)
        self.raw_rows.append({"ticker": ticker.upper(), "raw": safe_raw, "diagnostics": safe_diag})
        self.normalized_rows.extend(event.to_dict() for event in events)
        self.status_rows.append(safe_diag)
        write_marketaux_provider_outputs(self.raw_rows, self.normalized_rows, self.status_rows)


def normalize_marketaux_news(data: Any, ticker: str, *, limit: int = 3) -> list[NewsCatalystEvent]:
    ticker = ticker.upper().strip()
    rows = data.get("data", []) if isinstance(data, dict) and isinstance(data.get("data"), list) else []
    output: list[NewsCatalystEvent] = []
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            continue
        entity = _matching_entity(row, ticker)
        if entity is None:
            continue
        headline = str(row.get("title") or "").strip()
        if not headline:
            continue
        event = NewsCatalystEvent(
            ticker=ticker,
            headline=headline,
            summary=str(row.get("description") or row.get("snippet") or "").strip(),
            source=_source_name(row.get("source")),
            source_url=str(row.get("url") or "").strip(),
            published_at=str(row.get("published_at") or "").strip() or None,
            fetched_at=utc_now(),
            provider="marketaux",
            category=str(entity.get("type") or "company_news").strip() or "company_news",
            relevance_score=_score(row.get("relevance_score"), entity.get("match_score")),
            provider_sentiment_score=_float(entity.get("sentiment_score")),
            match_score=_float(entity.get("match_score")),
            image_url=str(row.get("image_url") or "").strip(),
            language=str(row.get("language") or "").strip(),
            raw_event_id=str(row.get("uuid") or f"marketaux-{ticker}-{index}"),
            symbols=_symbols(row, ticker),
            entities=[_safe_entity(entity)],
        )
        _apply_provider_sentiment(event)
        output.append(classify_event(event))
        if len(output) >= int(limit or 3):
            break
    return output


def _matching_entity(row: dict[str, Any], ticker: str) -> dict[str, Any] | None:
    entities = row.get("entities")
    if not isinstance(entities, list):
        return None
    ticker = ticker.upper()
    for entity in entities:
        if not isinstance(entity, dict):
            continue
        if str(entity.get("symbol") or "").upper() == ticker:
            return entity
    return None


def _apply_provider_sentiment(event: NewsCatalystEvent) -> None:
    score = event.provider_sentiment_score
    if score is None:
        return
    if score >= 0.25:
        event.sentiment_label = "positive"
    elif score <= -0.25:
        event.sentiment_label = "negative"
    else:
        event.sentiment_label = "neutral"


def _source_name(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return str(value.get("name") or value.get("domain") or "Marketaux").strip()
    return "Marketaux"


def _symbols(row: dict[str, Any], ticker: str) -> list[str]:
    symbols: list[str] = []
    for entity in row.get("entities", []) if isinstance(row.get("entities"), list) else []:
        if isinstance(entity, dict) and entity.get("symbol"):
            symbols.append(str(entity["symbol"]).upper())
    if ticker.upper() not in symbols:
        symbols.append(ticker.upper())
    return symbols


def _safe_entity(entity: dict[str, Any]) -> dict[str, Any]:
    return {
        key: entity.get(key)
        for key in (
            "symbol",
            "name",
            "exchange",
            "country",
            "type",
            "industry",
            "match_score",
            "sentiment_score",
        )
        if key in entity
    }


def _score(*values: Any) -> int:
    best = 0.0
    for value in values:
        parsed = _float(value)
        if parsed is None:
            continue
        best = max(best, parsed)
    if best <= 1:
        best *= 100
    return int(max(0, min(100, round(best))))


def _float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value).strip())
    except ValueError:
        return None


def _status_from_payload(data: Any) -> str:
    if isinstance(data, dict):
        if isinstance(data.get("data"), list):
            return "succeeded" if data["data"] else "no_results"
        error = data.get("error")
        if isinstance(error, dict):
            return _marketaux_error_status(str(error.get("code") or error.get("type") or error.get("message") or ""))
        lower = _safe_message(data, "").lower()
        if lower:
            return _marketaux_error_status(lower)
    return "invalid_response"


def _marketaux_error_status(text: str) -> str:
    lower = text.lower()
    if "usage_limit" in lower or "usage limit" in lower or "payment required" in lower:
        return "usage_limit_reached"
    if "rate_limit" in lower or "rate limit" in lower or "too many" in lower:
        return "rate_limited"
    if "invalid_api_token" in lower or "invalid token" in lower or "unauthorized" in lower:
        return "unauthorized"
    if "endpoint_access_restricted" in lower or "restricted" in lower:
        return "restricted"
    if "malformed" in lower or "invalid request" in lower:
        return "invalid_response"
    return "failed"


def _exception_status(exc: Exception) -> str:
    text = str(exc).lower()
    if "timed out" in text or "timeout" in text:
        return "timeout"
    if "429" in text or "rate limit" in text:
        return "rate_limited"
    if "401" in text or "403" in text or "unauthorized" in text:
        return "unauthorized"
    return "failed"


def _http_status(status_code: int, data: Any) -> str:
    if status_code == 402:
        return "usage_limit_reached"
    if status_code == 429:
        return "rate_limited"
    if status_code == 401:
        return "unauthorized"
    if status_code == 403:
        payload_status = _status_from_payload(data)
        return payload_status if payload_status in {"restricted", "rate_limited", "usage_limit_reached"} else "restricted"
    if status_code == 400:
        return _status_from_payload(data)
    if status_code >= 500:
        return "failed"
    return _status_from_payload(data)


def _safe_message(data: Any, api_key: str | None) -> str:
    if isinstance(data, dict):
        error = data.get("error")
        if isinstance(error, dict):
            text = " ".join(str(error.get(key) or "") for key in ("code", "message"))
        else:
            text = " ".join(str(data.get(key) or "") for key in ("error", "message", "msg"))
    else:
        text = str(data or "")
    return text.replace(api_key or "", "[REDACTED]")


def resolve_marketaux_api_key(provider_config: dict[str, Any] | None = None) -> str:
    provider_config = provider_config or {}
    return (
        get_env("QAVOREL_MARKETAUX_API_KEY")
        or get_env("MARKETAUX_API_KEY")
        or str(provider_config.get("marketaux_api_key") or "")
    )


def write_marketaux_provider_outputs(raw_rows: list[dict[str, Any]], normalized_rows: list[dict[str, Any]], status_rows: list[dict[str, Any]]) -> dict[str, str]:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    ROOT_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    status_payload = {
        "generated_at": utc_now(),
        "provider": "marketaux",
        "tickers_checked": [row.get("ticker") for row in status_rows],
        "calls_made": sum(1 for row in status_rows if row.get("provider_status") not in {"not_configured"}),
        "calls_succeeded": sum(1 for row in status_rows if row.get("provider_status") == "succeeded"),
        "no_results_count": sum(1 for row in status_rows if row.get("provider_status") == "no_results"),
        "usage_limit_reached_count": sum(1 for row in status_rows if row.get("provider_status") == "usage_limit_reached"),
        "rate_limited_count": sum(1 for row in status_rows if row.get("provider_status") == "rate_limited"),
        "restricted_count": sum(1 for row in status_rows if row.get("provider_status") == "restricted"),
        "unauthorized_count": sum(1 for row in status_rows if row.get("provider_status") == "unauthorized"),
        "failed_count": sum(1 for row in status_rows if row.get("provider_status") in {"failed", "timeout", "invalid_response"}),
        "statuses": status_rows,
    }
    RAW_JSON.write_text(json.dumps({"generated_at": utc_now(), "provider": "marketaux", "responses": raw_rows}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    NORMALIZED_JSON.write_text(json.dumps({"generated_at": utc_now(), "provider": "marketaux", "events": normalized_rows}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    PROVIDER_STATUS_JSON.write_text(json.dumps(status_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    PROVIDER_STATUS_HTML.write_text(render_marketaux_status_html(status_payload), encoding="utf-8")
    DIAGNOSTICS_JSON.write_text(json.dumps(status_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    DIAGNOSTICS_HTML.write_text(render_marketaux_status_html(status_payload), encoding="utf-8")
    return {
        "raw_json": str(RAW_JSON),
        "normalized_json": str(NORMALIZED_JSON),
        "provider_status_json": str(PROVIDER_STATUS_JSON),
        "provider_status_html": str(PROVIDER_STATUS_HTML),
        "diagnostics_json": str(DIAGNOSTICS_JSON),
        "diagnostics_html": str(DIAGNOSTICS_HTML),
    }


def render_marketaux_status_html(payload: dict[str, Any]) -> str:
    rows = ""
    for row in payload.get("statuses", []):
        rows += (
            "<tr>"
            f"<td>{html.escape(str(row.get('ticker') or ''))}</td>"
            f"<td>{html.escape(str(row.get('provider_status') or ''))}</td>"
            f"<td>{html.escape(str(row.get('event_count') or row.get('raw_event_count') or 0))}</td>"
            f"<td>{html.escape(str(row.get('status_code') or ''))}</td>"
            f"<td>{html.escape(str(row.get('from_utc') or ''))}</td>"
            f"<td>{html.escape(str(row.get('to_utc') or ''))}</td>"
            f"<td>{html.escape(str(row.get('error_type') or ''))}</td>"
            "</tr>"
        )
    rows = rows or "<tr><td colspan='7'>No Marketaux provider rows.</td></tr>"
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Marketaux News Provider Status</title>"
        "<style>body{font-family:Arial,sans-serif;margin:28px;color:#111827}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left}</style>"
        "</head><body><h1>Qavorel Marketaux News Provider Status</h1>"
        f"<p>Calls made: {html.escape(str(payload.get('calls_made') or 0))}. Succeeded: {html.escape(str(payload.get('calls_succeeded') or 0))}. No results: {html.escape(str(payload.get('no_results_count') or 0))}. Usage limit: {html.escape(str(payload.get('usage_limit_reached_count') or 0))}.</p>"
        "<table><thead><tr><th>Ticker</th><th>Status</th><th>Events</th><th>HTTP</th><th>From UTC</th><th>To UTC</th><th>Error</th></tr></thead>"
        f"<tbody>{rows}</tbody></table></body></html>"
    )


def _redact_dict(data: dict[str, Any], api_key: str | None) -> dict[str, Any]:
    text = json.dumps(data, sort_keys=True, default=str)
    if api_key:
        text = text.replace(api_key, "[REDACTED]")
    return json.loads(text)


def _redact_value(data: Any, api_key: str | None) -> Any:
    text = json.dumps(data, sort_keys=True, default=str)
    if api_key:
        text = text.replace(api_key, "[REDACTED]")
    try:
        return json.loads(text)
    except Exception:
        return text


def _json_or_message(body: str) -> Any:
    try:
        return json.loads(body)
    except Exception:
        return {"message": body}


def _date_range_utc(lookback_hours: int) -> tuple[str, str]:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    start = now - timedelta(hours=lookback_hours)
    return start.isoformat().replace("+00:00", "Z"), now.isoformat().replace("+00:00", "Z")


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Fetch Marketaux news for one or more tickers.")
    parser.add_argument("--symbol")
    parser.add_argument("--symbols")
    parser.add_argument("--lookback-hours", type=int, default=72)
    parser.add_argument("--limit", type=int, default=3)
    args = parser.parse_args(argv)
    symbols = args.symbols or args.symbol
    if not symbols:
        parser.error("one of --symbol or --symbols is required")
    provider = MarketauxNewsProvider({})
    statuses = []
    total_events = 0
    for symbol in [item.strip().upper() for item in str(symbols).split(",") if item.strip()]:
        events, diag = provider.fetch(symbol, lookback_hours=args.lookback_hours, limit=args.limit)
        total_events += len(events)
        statuses.append(str(diag.get("provider_status") or "failed"))
        print(f"{symbol}: Marketaux status {diag.get('provider_status')} headlines={len(events)}")
    print(f"Total headlines: {total_events}")
    print(f"Provider status: {PROVIDER_STATUS_HTML}")
    return 0 if statuses and all(status in {"succeeded", "no_results"} for status in statuses) else 2


if __name__ == "__main__":
    raise SystemExit(main())
