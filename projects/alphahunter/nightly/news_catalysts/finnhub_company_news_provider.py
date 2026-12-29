"""Finnhub company-news provider adapter."""

from __future__ import annotations

import json
import html
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
try:
    from zoneinfo import ZoneInfo
except Exception:  # pragma: no cover
    ZoneInfo = None  # type: ignore

from projects.alphahunter.nightly.providers.env_loader import get_env

from .news_classifier import classify_event
from .news_types import NewsCatalystEvent, utc_now

OUTPUT_DIR = Path("projects/alphahunter/output/nightly/news_catalysts/finnhub")
ROOT_OUTPUT_DIR = Path("projects/alphahunter/output/nightly/news_catalysts")
PROVIDER_STATUS_JSON = OUTPUT_DIR / "latest_finnhub_news_provider_status.json"
PROVIDER_STATUS_HTML = OUTPUT_DIR / "latest_finnhub_news_provider_status.html"
RAW_JSON = OUTPUT_DIR / "latest_finnhub_news_raw.json"
NORMALIZED_JSON = OUTPUT_DIR / "latest_finnhub_news_normalized.json"
DIAGNOSTICS_JSON = ROOT_OUTPUT_DIR / "latest_finnhub_diagnostics.json"
DIAGNOSTICS_HTML = ROOT_OUTPUT_DIR / "latest_finnhub_diagnostics.html"


class FinnhubCompanyNewsProvider:
    provider_name = "finnhub"
    base_url = "https://finnhub.io/api/v1/company-news"

    def __init__(self, provider_config: dict[str, Any] | None = None) -> None:
        provider_config = provider_config or {}
        self.api_key = resolve_finnhub_api_key(provider_config)
        runtime = provider_config.get("provider_runtime", {}) if isinstance(provider_config.get("provider_runtime"), dict) else {}
        finnhub_cfg = provider_config.get("finnhub_news", {}) if isinstance(provider_config.get("finnhub_news"), dict) else {}
        self.timeout = int(finnhub_cfg.get("timeout_seconds") or runtime.get("request_timeout_seconds", 10))
        self.raw_rows: list[dict[str, Any]] = []
        self.normalized_rows: list[dict[str, Any]] = []
        self.status_rows: list[dict[str, Any]] = []

    @property
    def available(self) -> bool:
        return bool(self.api_key)

    def fetch(self, ticker: str, *, lookback_hours: int = 72, limit: int = 10) -> tuple[list[NewsCatalystEvent], dict[str, Any]]:
        start, end = _date_range(lookback_hours)
        params = {
            "symbol": ticker.upper(),
            "from": start,
            "to": end,
            "token": self.api_key,
        }
        safe_url = self.base_url + "?" + urllib.parse.urlencode({**params, "token": "[REDACTED]"})
        diagnostics = {"provider": self.provider_name, "ticker": ticker.upper(), "endpoint": safe_url, "from": start, "to": end}
        if not self.api_key:
            diagnostics.update({"success": False, "provider_status": "not_configured", "error_type": "missing_api_key"})
            self._record(ticker, None, [], diagnostics)
            return [], diagnostics
        url = self.base_url + "?" + urllib.parse.urlencode(params)
        try:
            from projects.alphahunter.trading.finnhub_http import FinnhubHTTPError, finnhub_get_json

            data = finnhub_get_json(url, timeout_seconds=self.timeout, opener=urllib.request.urlopen)
            status_code = 200
            content_type = "application/json"
        except FinnhubHTTPError as exc:
            diagnostics.update(
                {
                    "success": False,
                    "provider_status": _http_status(int(exc.status_code or 0), {}),
                    "status_code": exc.status_code,
                    "error_type": "HTTPError",
                    "error_message": f"HTTPError:{exc.status_code}",
                }
            )
            self._record(ticker, None, [], diagnostics)
            return [], diagnostics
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
            diagnostics.update({"success": False, "provider_status": "invalid_response", "error_type": type(exc).__name__, "error_message": "Finnhub response was not valid JSON."})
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
        events = normalize_finnhub_company_news(data, ticker, limit=limit)
        if not events:
            diagnostics["provider_status"] = "no_results"
        diagnostics["event_count"] = len(events)
        diagnostics["raw_event_count"] = len(data) if isinstance(data, list) else 0
        self._record(ticker, data, events, diagnostics)
        return events, diagnostics

    def _record(self, ticker: str, raw: Any, events: list[NewsCatalystEvent], diagnostics: dict[str, Any]) -> None:
        safe_diag = _redact_dict(diagnostics, self.api_key)
        self.raw_rows.append({"ticker": ticker.upper(), "raw": raw if not isinstance(raw, str) else _safe_message(raw, self.api_key), "diagnostics": safe_diag})
        self.normalized_rows.extend(event.to_dict() for event in events)
        self.status_rows.append(safe_diag)
        write_finnhub_provider_outputs(self.raw_rows, self.normalized_rows, self.status_rows)


def normalize_finnhub_company_news(data: Any, ticker: str, *, limit: int = 10) -> list[NewsCatalystEvent]:
    rows = data if isinstance(data, list) else []
    output: list[NewsCatalystEvent] = []
    ticker = ticker.upper()
    for index, row in enumerate(rows[:limit]):
        if not isinstance(row, dict):
            continue
        headline = str(row.get("headline") or "").strip()
        if not headline:
            continue
        published_at = row.get("datetime")
        published_text = None
        if isinstance(published_at, (int, float)):
            published_text = datetime.fromtimestamp(float(published_at), tz=timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        output.append(
            classify_event(
                NewsCatalystEvent(
                    ticker=ticker,
                    headline=headline,
                    summary=str(row.get("summary") or "").strip(),
                    source=str(row.get("source") or "Finnhub").strip(),
                    source_url=str(row.get("url") or "").strip(),
                    published_at=published_text,
                    fetched_at=utc_now(),
                    provider="finnhub",
                    category=str(row.get("category") or "company_news").strip() or "company_news",
                    raw_event_id=str(row.get("id") or f"finnhub-{ticker}-{index}"),
                    symbols=_symbols(row, ticker),
                )
            )
        )
    return output


def _status_from_payload(data: Any) -> str:
    if isinstance(data, list):
        return "succeeded" if data else "no_results"
    if isinstance(data, dict):
        text = _safe_message(data, "")
        lower = text.lower()
        if "rate limit" in lower or "limit exceeded" in lower:
            return "rate_limited"
        if "unauthorized" in lower or "invalid api key" in lower or "invalid token" in lower or "access denied" in lower:
            return "unauthorized"
        if "premium" in lower or "subscription" in lower or "restricted" in lower or "current plan" in lower:
            return "restricted"
        if lower:
            return "failed"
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
    if status_code == 429:
        return "rate_limited"
    if status_code in {401, 403}:
        payload_status = _status_from_payload(data)
        return payload_status if payload_status in {"restricted", "rate_limited"} else "unauthorized"
    if status_code >= 500:
        return "failed"
    return _status_from_payload(data)


def _safe_message(data: Any, api_key: str | None) -> str:
    if isinstance(data, dict):
        text = " ".join(str(data.get(key) or "") for key in ("error", "message", "msg"))
    else:
        text = str(data or "")
    return text.replace(api_key or "", "[REDACTED]")


def resolve_finnhub_api_key(provider_config: dict[str, Any] | None = None) -> str:
    provider_config = provider_config or {}
    return (
        get_env("QAVOREL_FINNHUB_API_KEY")
        or get_env("FINNHUB_API_KEY")
        or str(provider_config.get("finnhub_api_key") or "")
    )


def write_finnhub_provider_outputs(raw_rows: list[dict[str, Any]], normalized_rows: list[dict[str, Any]], status_rows: list[dict[str, Any]]) -> dict[str, str]:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    ROOT_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    status_payload = {
        "generated_at": utc_now(),
        "provider": "finnhub",
        "tickers_checked": [row.get("ticker") for row in status_rows],
        "calls_made": sum(1 for row in status_rows if row.get("provider_status") not in {"not_configured"}),
        "calls_succeeded": sum(1 for row in status_rows if row.get("provider_status") == "succeeded"),
        "no_results_count": sum(1 for row in status_rows if row.get("provider_status") == "no_results"),
        "rate_limited_count": sum(1 for row in status_rows if row.get("provider_status") == "rate_limited"),
        "unauthorized_count": sum(1 for row in status_rows if row.get("provider_status") == "unauthorized"),
        "failed_count": sum(1 for row in status_rows if row.get("provider_status") in {"failed", "timeout", "invalid_response"}),
        "statuses": status_rows,
    }
    RAW_JSON.write_text(json.dumps({"generated_at": utc_now(), "provider": "finnhub", "responses": raw_rows}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    NORMALIZED_JSON.write_text(json.dumps({"generated_at": utc_now(), "provider": "finnhub", "events": normalized_rows}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    PROVIDER_STATUS_JSON.write_text(json.dumps(status_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    PROVIDER_STATUS_HTML.write_text(render_finnhub_status_html(status_payload), encoding="utf-8")
    DIAGNOSTICS_JSON.write_text(json.dumps(status_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    DIAGNOSTICS_HTML.write_text(render_finnhub_status_html(status_payload), encoding="utf-8")
    return {
        "raw_json": str(RAW_JSON),
        "normalized_json": str(NORMALIZED_JSON),
        "provider_status_json": str(PROVIDER_STATUS_JSON),
        "provider_status_html": str(PROVIDER_STATUS_HTML),
        "diagnostics_json": str(DIAGNOSTICS_JSON),
        "diagnostics_html": str(DIAGNOSTICS_HTML),
    }


def render_finnhub_status_html(payload: dict[str, Any]) -> str:
    rows = ""
    for row in payload.get("statuses", []):
        rows += (
            "<tr>"
            f"<td>{html.escape(str(row.get('ticker') or ''))}</td>"
            f"<td>{html.escape(str(row.get('provider_status') or ''))}</td>"
            f"<td>{html.escape(str(row.get('event_count') or row.get('raw_event_count') or 0))}</td>"
            f"<td>{html.escape(str(row.get('status_code') or ''))}</td>"
            f"<td>{html.escape(str(row.get('from') or ''))}</td>"
            f"<td>{html.escape(str(row.get('to') or ''))}</td>"
            f"<td>{html.escape(str(row.get('error_type') or ''))}</td>"
            "</tr>"
        )
    rows = rows or "<tr><td colspan='7'>No Finnhub provider rows.</td></tr>"
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Finnhub News Provider Status</title>"
        "<style>body{font-family:Arial,sans-serif;margin:28px;color:#111827}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left}</style>"
        "</head><body><h1>Qavorel Finnhub News Provider Status</h1>"
        f"<p>Calls made: {html.escape(str(payload.get('calls_made') or 0))}. Succeeded: {html.escape(str(payload.get('calls_succeeded') or 0))}. No results: {html.escape(str(payload.get('no_results_count') or 0))}.</p>"
        "<table><thead><tr><th>Ticker</th><th>Status</th><th>Events</th><th>HTTP</th><th>From</th><th>To</th><th>Error</th></tr></thead>"
        f"<tbody>{rows}</tbody></table></body></html>"
    )


def _redact_dict(data: dict[str, Any], api_key: str | None) -> dict[str, Any]:
    text = json.dumps(data, sort_keys=True, default=str)
    if api_key:
        text = text.replace(api_key, "[REDACTED]")
    return json.loads(text)


def _json_or_message(body: str) -> Any:
    try:
        return json.loads(body)
    except Exception:
        return {"message": body}


def _symbols(row: dict[str, Any], ticker: str) -> list[str]:
    related = row.get("related")
    if isinstance(related, str) and related.strip():
        return [item.strip().upper() for item in related.split(",") if item.strip()]
    if isinstance(related, list):
        return [str(item).strip().upper() for item in related if str(item).strip()]
    return [ticker.upper()]


def _date_range(lookback_hours: int) -> tuple[str, str]:
    tz = ZoneInfo("America/New_York") if ZoneInfo is not None else timezone.utc
    now = datetime.now(tz)
    start = now - timedelta(hours=lookback_hours)
    return start.date().isoformat(), now.date().isoformat()


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Fetch Finnhub company news for one ticker.")
    parser.add_argument("--symbol", required=True)
    parser.add_argument("--lookback-hours", type=int, default=72)
    parser.add_argument("--limit", type=int, default=10)
    args = parser.parse_args(argv)
    provider = FinnhubCompanyNewsProvider({})
    events, diag = provider.fetch(args.symbol, lookback_hours=args.lookback_hours, limit=args.limit)
    print(f"Finnhub status: {diag.get('provider_status')}")
    print(f"Headlines: {len(events)}")
    print(f"Provider status: {PROVIDER_STATUS_HTML}")
    return 0 if diag.get("provider_status") in {"succeeded", "no_results"} else 2


if __name__ == "__main__":
    raise SystemExit(main())
