"""Capability probe for Marketaux news access."""

from __future__ import annotations

import html
import json
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError

from .marketaux_news_provider import resolve_marketaux_api_key
from .news_types import utc_now


OUTPUT_DIR = Path("projects/alphahunter/output/nightly/news_catalysts/marketaux")
PROBE_JSON = OUTPUT_DIR / "latest_marketaux_capability_probe.json"
PROBE_HTML = OUTPUT_DIR / "latest_marketaux_capability_probe.html"
CAPABILITIES_JSON = OUTPUT_DIR / "latest_marketaux_capabilities.json"
BASE_URL = "https://api.marketaux.com/v1/news/all"


def run_marketaux_capability_probe(
    *,
    symbol: str = "AAPL",
    provider_config: dict[str, Any] | None = None,
    timeout: int = 10,
) -> dict[str, Any]:
    provider_config = provider_config or {}
    api_key = resolve_marketaux_api_key(provider_config)
    symbol = symbol.upper().strip() or "AAPL"
    generated_at = utc_now()
    steps: list[dict[str, Any]] = []
    if not api_key:
        generic = _not_configured_step("generic_news")
        symbol_step = _not_configured_step("symbol_news")
    else:
        generic = _call_marketaux(
            "generic_news",
            {"api_token": api_key, "limit": 1},
            api_key=api_key,
            timeout=timeout,
        )
        symbol_step = _call_marketaux(
            "symbol_news",
            {
                "api_token": api_key,
                "symbols": symbol,
                "language": "en",
                "must_have_entities": "true",
                "filter_entities": "true",
                "limit": 3,
            },
            api_key=api_key,
            timeout=timeout,
        )
    steps.extend([generic, symbol_step])
    capabilities = _capabilities_from_steps(steps, api_key_present=bool(api_key), generated_at=generated_at)
    provider_calls_made = 0 if not api_key else len(steps)
    payload = {
        "generated_at": generated_at,
        "provider": "marketaux",
        "symbol": symbol,
        "api_key_present": bool(api_key),
        "provider_calls_made": provider_calls_made,
        "steps": steps,
        "capabilities": capabilities,
    }
    write_marketaux_capability_outputs(payload, capabilities)
    return payload


def ensure_marketaux_capabilities(
    *,
    symbol: str = "AAPL",
    provider_config: dict[str, Any] | None = None,
    timeout: int = 10,
    force: bool = False,
    max_age_hours: int = 24,
) -> dict[str, Any]:
    capabilities = load_marketaux_capabilities()
    if force or marketaux_capability_probe_due(capabilities, max_age_hours=max_age_hours):
        return run_marketaux_capability_probe(symbol=symbol, provider_config=provider_config, timeout=timeout)
    return {
        "generated_at": utc_now(),
        "provider": "marketaux",
        "symbol": symbol.upper().strip() or "AAPL",
        "api_key_present": bool(capabilities.get("api_key_present")),
        "provider_calls_made": 0,
        "steps": [],
        "capabilities": capabilities,
        "cache_status": "capability_fresh",
    }


def load_marketaux_capabilities(path: str | Path | None = None) -> dict[str, Any]:
    source = Path(path) if path else CAPABILITIES_JSON
    if not source.exists():
        return {}
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return payload if isinstance(payload, dict) else {}


def marketaux_capability_probe_due(capabilities: dict[str, Any] | None = None, *, max_age_hours: int = 24) -> bool:
    capabilities = capabilities if capabilities is not None else load_marketaux_capabilities()
    if not capabilities:
        return True
    raw = str(capabilities.get("last_probe_at") or "").strip()
    if not raw:
        return True
    try:
        last = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return True
    age_seconds = (datetime.now(timezone.utc) - last.astimezone(timezone.utc)).total_seconds()
    return age_seconds > max(0, int(max_age_hours or 24)) * 3600


def marketaux_symbol_news_available(capabilities: dict[str, Any] | None = None) -> bool | None:
    capabilities = capabilities if capabilities is not None else load_marketaux_capabilities()
    if not capabilities:
        return None
    if capabilities.get("recommended_mode") in {"fallback_only", "disabled", "generic_only"}:
        return False
    if capabilities.get("symbol_news_available") is True:
        return True
    if capabilities.get("symbol_news_available") is False:
        return False
    return None


def write_marketaux_capability_outputs(payload: dict[str, Any], capabilities: dict[str, Any]) -> dict[str, str]:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    PROBE_JSON.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    PROBE_HTML.write_text(render_marketaux_capability_probe_html(payload), encoding="utf-8")
    CAPABILITIES_JSON.write_text(json.dumps(capabilities, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return {"probe_json": str(PROBE_JSON), "probe_html": str(PROBE_HTML), "capabilities_json": str(CAPABILITIES_JSON)}


def _call_marketaux(step_name: str, params: dict[str, Any], *, api_key: str, timeout: int) -> dict[str, Any]:
    safe_params = {**params, "api_token": "REDACTED"}
    endpoint = BASE_URL + "?" + urllib.parse.urlencode(safe_params)
    url = BASE_URL + "?" + urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            status_code = getattr(response, "status", None) or getattr(response, "code", None)
            content_type = response.headers.get("content-type") if getattr(response, "headers", None) else ""
            data = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        body = ""
        try:
            body = exc.read().decode("utf-8", errors="replace")
        except Exception:
            body = str(exc)
        data = _json_or_message(body)
        status = _probe_http_status(exc.code, data)
        return {
            "step": step_name,
            "endpoint": endpoint,
            "status": status,
            "success": False,
            "status_code": exc.code,
            "error_type": "HTTPError",
            "error_message": _safe_message(data, api_key),
        }
    except TimeoutError as exc:
        return {"step": step_name, "endpoint": endpoint, "status": "timeout", "success": False, "error_type": type(exc).__name__, "error_message": _safe_message(str(exc), api_key)}
    except URLError as exc:
        status = "timeout" if "timed out" in str(exc).lower() else "failed"
        return {"step": step_name, "endpoint": endpoint, "status": status, "success": False, "error_type": type(exc).__name__, "error_message": _safe_message(str(exc), api_key)}
    except json.JSONDecodeError:
        return {"step": step_name, "endpoint": endpoint, "status": "invalid_response", "success": False, "error_type": "JSONDecodeError", "error_message": "Marketaux response was not valid JSON."}
    except Exception as exc:
        return {"step": step_name, "endpoint": endpoint, "status": "failed", "success": False, "error_type": type(exc).__name__, "error_message": _safe_message(str(exc), api_key)}
    status = _probe_payload_status(data)
    article_count = len(data.get("data", [])) if isinstance(data, dict) and isinstance(data.get("data"), list) else 0
    return {
        "step": step_name,
        "endpoint": endpoint,
        "status": status,
        "success": status in {"succeeded", "no_results"},
        "status_code": status_code,
        "content_type": content_type,
        "article_count": article_count,
    }


def _capabilities_from_steps(steps: list[dict[str, Any]], *, api_key_present: bool, generated_at: str) -> dict[str, Any]:
    by_step = {str(step.get("step")): step for step in steps}
    generic = by_step.get("generic_news", {})
    symbol = by_step.get("symbol_news", {})
    generic_available = str(generic.get("status")) in {"succeeded", "no_results"}
    symbol_available = str(symbol.get("status")) in {"succeeded", "no_results"}
    symbol_status = str(symbol.get("status") or "")
    generic_status = str(generic.get("status") or "")
    entity_filters_available = bool(symbol_available)
    if not api_key_present:
        recommended = "disabled"
        last_status = "not_configured"
    elif symbol_available:
        recommended = "symbol_focused"
        last_status = symbol_status
    elif generic_available:
        recommended = "generic_only"
        last_status = symbol_status or generic_status
    else:
        recommended = "fallback_only"
        last_status = symbol_status or generic_status or "failed"
    return {
        "provider": "marketaux",
        "api_key_present": api_key_present,
        "generic_news_available": generic_available,
        "symbol_news_available": symbol_available,
        "entity_filters_available": entity_filters_available,
        "generic_probe_status": generic_status,
        "symbol_probe_status": symbol_status,
        "last_probe_status": last_status,
        "last_probe_at": generated_at,
        "recommended_mode": recommended,
    }


def _not_configured_step(step_name: str) -> dict[str, Any]:
    return {"step": step_name, "endpoint": BASE_URL + "?api_token=REDACTED", "status": "not_configured", "success": False, "error_type": "missing_api_key"}


def _probe_payload_status(data: Any) -> str:
    if isinstance(data, dict):
        if isinstance(data.get("data"), list):
            return "succeeded" if data["data"] else "no_results"
        error = data.get("error")
        if isinstance(error, dict):
            return _probe_error_status(str(error.get("code") or error.get("type") or error.get("message") or ""))
        text = _safe_message(data, "")
        if text:
            return _probe_error_status(text)
    return "invalid_response"


def _probe_http_status(status_code: int, data: Any) -> str:
    if status_code == 402:
        return "usage_limit_reached"
    if status_code == 429:
        return "rate_limited"
    if status_code == 401:
        return "unauthorized"
    if status_code == 403:
        parsed = _probe_payload_status(data)
        return parsed if parsed in {"endpoint_access_restricted", "rate_limited", "usage_limit_reached", "unauthorized"} else "endpoint_access_restricted"
    if status_code == 400:
        return _probe_payload_status(data)
    if status_code >= 500:
        return "failed"
    return _probe_payload_status(data)


def _probe_error_status(text: str) -> str:
    lower = text.lower()
    if "endpoint_access_restricted" in lower or "endpoint access restricted" in lower:
        return "endpoint_access_restricted"
    if "usage_limit" in lower or "usage limit" in lower:
        return "usage_limit_reached"
    if "rate_limit" in lower or "rate limit" in lower:
        return "rate_limited"
    if "invalid_api_token" in lower or "invalid token" in lower or "unauthorized" in lower:
        return "unauthorized"
    if "malformed" in lower or "invalid request" in lower:
        return "invalid_response"
    return "failed"


def _safe_message(data: Any, api_key: str | None) -> str:
    if isinstance(data, dict):
        error = data.get("error")
        if isinstance(error, dict):
            text = " ".join(str(error.get(key) or "") for key in ("code", "message"))
        else:
            text = " ".join(str(data.get(key) or "") for key in ("error", "message", "msg"))
    else:
        text = str(data or "")
    return text.replace(api_key or "", "REDACTED")


def _json_or_message(body: str) -> Any:
    try:
        return json.loads(body)
    except Exception:
        return {"message": body}


def render_marketaux_capability_probe_html(payload: dict[str, Any]) -> str:
    rows = "".join(
        "<tr>"
        f"<td>{html.escape(str(step.get('step') or ''))}</td>"
        f"<td>{html.escape(str(step.get('status') or ''))}</td>"
        f"<td>{'yes' if step.get('success') else 'no'}</td>"
        f"<td>{html.escape(str(step.get('status_code') or ''))}</td>"
        f"<td>{html.escape(str(step.get('article_count') or 0))}</td>"
        f"<td>{html.escape(str(step.get('error_type') or ''))}</td>"
        "</tr>"
        for step in payload.get("steps", [])
    ) or "<tr><td colspan='6'>No probe steps.</td></tr>"
    caps = payload.get("capabilities", {})
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Marketaux Capability Probe</title>"
        "<style>body{font-family:Arial,sans-serif;margin:28px;color:#111827}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left}</style>"
        "</head><body><h1>Qavorel Marketaux Capability Probe</h1>"
        f"<p>Generated: {html.escape(str(payload.get('generated_at') or ''))}</p>"
        f"<p>Recommended mode: <strong>{html.escape(str(caps.get('recommended_mode') or 'unknown'))}</strong></p>"
        f"<p>Generic news available: {html.escape(str(caps.get('generic_news_available')))}. Symbol news available: {html.escape(str(caps.get('symbol_news_available')))}. Entity filters available: {html.escape(str(caps.get('entity_filters_available')))}.</p>"
        "<table><thead><tr><th>Step</th><th>Status</th><th>Success</th><th>HTTP</th><th>Articles</th><th>Error</th></tr></thead>"
        f"<tbody>{rows}</tbody></table></body></html>"
    )


def print_curl_template(symbol: str = "AAPL") -> None:
    print(
        'curl -sG "https://api.marketaux.com/v1/news/all" \\\n'
        '  --data-urlencode "api_token=$QAVOREL_MARKETAUX_API_KEY" \\\n'
        f'  --data-urlencode "symbols={symbol.upper()}" \\\n'
        '  --data-urlencode "language=en" \\\n'
        '  --data-urlencode "must_have_entities=true" \\\n'
        '  --data-urlencode "filter_entities=true" \\\n'
        '  --data-urlencode "limit=3"'
    )


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Probe Marketaux generic and symbol-filtered news capabilities.")
    parser.add_argument("--symbol", default="AAPL")
    parser.add_argument("--print-curl-template", action="store_true")
    args = parser.parse_args(argv)
    if args.print_curl_template:
        print_curl_template(args.symbol)
        return 0
    payload = run_marketaux_capability_probe(symbol=args.symbol)
    caps = payload.get("capabilities", {})
    print(f"Marketaux recommended mode: {caps.get('recommended_mode')}")
    print(f"Generic news available: {caps.get('generic_news_available')}")
    print(f"Symbol news available: {caps.get('symbol_news_available')}")
    print(f"Capability report: {PROBE_HTML}")
    return 0 if caps.get("recommended_mode") in {"symbol_focused", "generic_only"} else 2


if __name__ == "__main__":
    raise SystemExit(main())
