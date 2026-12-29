"""S&P 500 constituent cache and explicit refresh support."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import NIGHTLY_DIR, resolve_path
from ..providers.env_loader import load_provider_env
from ..providers.fmp_client import FMPClient
from .core_watchlist_types import SP500Constituent

BUNDLED_SP500_PATH = NIGHTLY_DIR / "config" / "sp500_constituents_bundled.json"
MIN_COMPLETE_SP500_COUNT = 490


STATIC_SP500_SEED = [
    ("AAPL", "Apple Inc.", "Information Technology", "Technology Hardware"),
    ("MSFT", "Microsoft Corporation", "Information Technology", "Software"),
    ("NVDA", "NVIDIA Corporation", "Information Technology", "Semiconductors"),
    ("AVGO", "Broadcom Inc.", "Information Technology", "Semiconductors"),
    ("AMD", "Advanced Micro Devices, Inc.", "Information Technology", "Semiconductors"),
    ("CRM", "Salesforce, Inc.", "Information Technology", "Software"),
    ("ADBE", "Adobe Inc.", "Information Technology", "Software"),
    ("ORCL", "Oracle Corporation", "Information Technology", "Software"),
    ("ACN", "Accenture plc", "Information Technology", "IT Services"),
    ("NOW", "ServiceNow, Inc.", "Information Technology", "Software"),
    ("HPE", "Hewlett Packard Enterprise Company", "Information Technology", "Technology Hardware"),
    ("MRVL", "Marvell Technology, Inc.", "Information Technology", "Semiconductors"),
    ("GOOGL", "Alphabet Inc.", "Communication Services", "Interactive Media"),
    ("META", "Meta Platforms, Inc.", "Communication Services", "Interactive Media"),
    ("NFLX", "Netflix, Inc.", "Communication Services", "Entertainment"),
    ("DIS", "The Walt Disney Company", "Communication Services", "Entertainment"),
    ("AMZN", "Amazon.com, Inc.", "Consumer Discretionary", "Broadline Retail"),
    ("TSLA", "Tesla, Inc.", "Consumer Discretionary", "Automobiles"),
    ("HD", "The Home Depot, Inc.", "Consumer Discretionary", "Specialty Retail"),
    ("MCD", "McDonald's Corporation", "Consumer Discretionary", "Hotels Restaurants Leisure"),
    ("NKE", "NIKE, Inc.", "Consumer Discretionary", "Textiles Apparel"),
    ("COST", "Costco Wholesale Corporation", "Consumer Staples", "Consumer Staples Distribution"),
    ("WMT", "Walmart Inc.", "Consumer Staples", "Consumer Staples Distribution"),
    ("PG", "Procter & Gamble Company", "Consumer Staples", "Household Products"),
    ("KO", "The Coca-Cola Company", "Consumer Staples", "Beverages"),
    ("PEP", "PepsiCo, Inc.", "Consumer Staples", "Beverages"),
    ("DG", "Dollar General Corporation", "Consumer Staples", "Consumer Staples Distribution"),
    ("JPM", "JPMorgan Chase & Co.", "Financials", "Banks"),
    ("BAC", "Bank of America Corporation", "Financials", "Banks"),
    ("V", "Visa Inc.", "Financials", "Financial Services"),
    ("MA", "Mastercard Incorporated", "Financials", "Financial Services"),
    ("GS", "The Goldman Sachs Group, Inc.", "Financials", "Capital Markets"),
    ("BLK", "BlackRock, Inc.", "Financials", "Capital Markets"),
    ("LLY", "Eli Lilly and Company", "Health Care", "Pharmaceuticals"),
    ("UNH", "UnitedHealth Group Incorporated", "Health Care", "Health Care Providers"),
    ("JNJ", "Johnson & Johnson", "Health Care", "Pharmaceuticals"),
    ("MRK", "Merck & Co., Inc.", "Health Care", "Pharmaceuticals"),
    ("ABBV", "AbbVie Inc.", "Health Care", "Biotechnology"),
    ("TMO", "Thermo Fisher Scientific Inc.", "Health Care", "Life Sciences Tools"),
    ("XOM", "Exxon Mobil Corporation", "Energy", "Oil Gas Consumable Fuels"),
    ("CVX", "Chevron Corporation", "Energy", "Oil Gas Consumable Fuels"),
    ("COP", "ConocoPhillips", "Energy", "Oil Gas Consumable Fuels"),
    ("SLB", "Schlumberger Limited", "Energy", "Energy Equipment Services"),
    ("CAT", "Caterpillar Inc.", "Industrials", "Machinery"),
    ("GE", "GE Aerospace", "Industrials", "Aerospace Defense"),
    ("HON", "Honeywell International Inc.", "Industrials", "Industrial Conglomerates"),
    ("UNP", "Union Pacific Corporation", "Industrials", "Ground Transportation"),
    ("RTX", "RTX Corporation", "Industrials", "Aerospace Defense"),
    ("ETN", "Eaton Corporation plc", "Industrials", "Electrical Equipment"),
    ("GNRC", "Generac Holdings Inc.", "Industrials", "Electrical Equipment"),
    ("NEE", "NextEra Energy, Inc.", "Utilities", "Electric Utilities"),
    ("DUK", "Duke Energy Corporation", "Utilities", "Electric Utilities"),
    ("SO", "The Southern Company", "Utilities", "Electric Utilities"),
    ("LIN", "Linde plc", "Materials", "Chemicals"),
    ("SHW", "The Sherwin-Williams Company", "Materials", "Chemicals"),
    ("APD", "Air Products and Chemicals, Inc.", "Materials", "Chemicals"),
    ("PLD", "Prologis, Inc.", "Real Estate", "Industrial REITs"),
    ("AMT", "American Tower Corporation", "Real Estate", "Telecom REITs"),
    ("EQIX", "Equinix, Inc.", "Real Estate", "Specialized REITs"),
    ("CSCO", "Cisco Systems, Inc.", "Information Technology", "Communications Equipment"),
    ("PANW", "Palo Alto Networks, Inc.", "Information Technology", "Software"),
    ("ADP", "Automatic Data Processing, Inc.", "Industrials", "Professional Services"),
    ("PAYC", "Paycom Software, Inc.", "Industrials", "Professional Services"),
    ("ROK", "Rockwell Automation, Inc.", "Industrials", "Electrical Equipment"),
    ("TDY", "Teledyne Technologies Incorporated", "Industrials", "Aerospace Defense"),
    ("HUBB", "Hubbell Incorporated", "Industrials", "Electrical Equipment"),
    ("XYL", "Xylem Inc.", "Industrials", "Machinery"),
    ("IEX", "IDEX Corporation", "Industrials", "Machinery"),
    ("URI", "United Rentals, Inc.", "Industrials", "Trading Companies"),
    ("FIS", "Fidelity National Information Services, Inc.", "Financials", "Financial Services"),
    ("GPN", "Global Payments Inc.", "Financials", "Financial Services"),
    ("GM", "General Motors Company", "Consumer Discretionary", "Automobiles"),
    ("DVN", "Devon Energy Corporation", "Energy", "Oil Gas Consumable Fuels"),
    ("FSLR", "First Solar, Inc.", "Information Technology", "Semiconductors"),
    ("ENPH", "Enphase Energy, Inc.", "Information Technology", "Semiconductors"),
    ("ALB", "Albemarle Corporation", "Materials", "Chemicals"),
    ("AXON", "Axon Enterprise, Inc.", "Industrials", "Aerospace Defense"),
    ("TPL", "Texas Pacific Land Corporation", "Energy", "Oil Gas Consumable Fuels"),
    ("SMCI", "Super Micro Computer, Inc.", "Information Technology", "Technology Hardware"),
    ("BWA", "BorgWarner Inc.", "Consumer Discretionary", "Automobile Components"),
    ("NTAP", "NetApp, Inc.", "Information Technology", "Technology Hardware"),
    ("GEN", "Gen Digital Inc.", "Information Technology", "Software"),
    ("TTD", "The Trade Desk, Inc.", "Communication Services", "Media"),
]


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def load_bundled_sp500_constituents() -> tuple[list[SP500Constituent], dict[str, Any]]:
    path = BUNDLED_SP500_PATH
    if not path.exists():
        constituents = [SP500Constituent(ticker=t, company_name=n, sector=s, industry=i, source="static_seed") for t, n, s, i in STATIC_SP500_SEED]
        return constituents, {
            "source": "static_seed",
            "path": str(path),
            "warning": "Bundled S&P 500 constituent file missing; used incomplete static seed without provider calls.",
            "constituent_count": len(constituents),
        }
    payload = json.loads(path.read_text(encoding="utf-8"))
    rows = payload.get("constituents", payload if isinstance(payload, list) else [])
    constituents = [_normalize_constituent(row, source="bundled_static") for row in rows if isinstance(row, dict)]
    constituents = [item for item in constituents if item.ticker]
    warning = None
    if len(constituents) < MIN_COMPLETE_SP500_COUNT:
        warning = f"Bundled S&P 500 list has only {len(constituents)} names; expected a complete constituent snapshot."
    return constituents, {
        "source": "bundled_static",
        "path": str(path),
        "warning": warning,
        "constituent_count": len(constituents),
        "as_of": payload.get("as_of") if isinstance(payload, dict) else None,
        "retrieved_at": payload.get("retrieved_at") if isinstance(payload, dict) else None,
        "source_url": payload.get("source_url") if isinstance(payload, dict) else None,
        "source_name": payload.get("source_name") if isinstance(payload, dict) else None,
        "source_note": payload.get("source_note") if isinstance(payload, dict) else None,
    }


def load_sp500_constituents(config: dict[str, Any]) -> tuple[list[SP500Constituent], dict[str, Any]]:
    path = resolve_path(config.get("input_files", {}).get("cached_sp500_constituents_json", "projects/alphahunter/output/nightly/core_watchlist/sp500_constituents_cache.json"))
    if path.exists():
        payload = json.loads(path.read_text(encoding="utf-8"))
        rows = payload.get("constituents", payload if isinstance(payload, list) else [])
        constituents = [_normalize_constituent(row, source="local_cache") for row in rows if isinstance(row, dict)]
        loaded = [item for item in constituents if item.ticker]
        if loaded:
            return loaded, {"source": "local_cache", "path": str(path), "warning": None, "constituent_count": len(loaded)}
    constituents, meta = load_bundled_sp500_constituents()
    warning = meta.get("warning") or "S&P 500 constituent cache missing; used bundled complete constituent list without provider calls."
    return constituents, {**meta, "cache_path": str(path), "warning": warning}


def build_sp500_refresh_url(config: dict[str, Any], *, redacted: bool = False) -> str:
    load_provider_env()
    client = FMPClient(_fmp_refresh_client_config(config))
    return client.build_fmp_url("sp500_constituent", {}, redacted=redacted)


def refresh_sp500_constituents(config: dict[str, Any], *, max_fmp_calls: int = 1) -> dict[str, Any]:
    if max_fmp_calls < 1:
        raise ValueError("S&P 500 constituent refresh requires max_fmp_calls >= 1")
    load_provider_env()
    redacted_url = build_sp500_refresh_url(config, redacted=True)
    client_config = _fmp_refresh_client_config(config, max_fmp_calls=max_fmp_calls)
    client = FMPClient(client_config)
    errors: list[str] = []
    rows: list[dict[str, Any]] = []
    response = client.request_json("sp500_constituent", {}, data_type="sp500_constituents", ticker="_SP500")
    if response.success:
        try:
            rows = _extract_constituent_rows(response.data)
        except ValueError as exc:
            errors.append(str(exc))
            response.success = False
            response.error_type = "unexpected_response_shape"
            response.error_message_sanitized = str(exc)
    else:
        errors.append(response.error_message_sanitized or response.error_type or "unknown FMP error")
    output = config.get("output", {})
    cache_path = resolve_path(config.get("input_files", {}).get("cached_sp500_constituents_json", "projects/alphahunter/output/nightly/core_watchlist/sp500_constituents_cache.json"))
    report_path = cache_path.with_name("sp500_constituents_refresh_report.md")
    report_json_path = cache_path.with_name("sp500_constituents_refresh_report.json")
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    constituents = [_normalize_constituent(row, source="fmp_stable").to_dict() for row in rows if isinstance(row, dict)] if response.success else []
    budget = client.fmp_budget
    payload = {
        "generated_at": utc_now(),
        "source": "fmp_stable",
        "endpoint_family": response.endpoint_family,
        "endpoint_name": response.endpoint_name,
        "url_path_sanitized": response.url_path_sanitized,
        "http_status": response.status_code,
        "error_type": response.error_type,
        "error_sanitized": response.error_message_sanitized,
        "constituents": constituents,
        "fmp_calls_made": int(budget.get("requests_attempted", 0)),
        "fmp_requests_succeeded": int(budget.get("requests_succeeded", 0)) if response.success else 0,
        "fmp_requests_failed": int(budget.get("requests_failed", 0)) if not response.success else int(budget.get("requests_failed", 0)),
        "errors": errors,
        "runtime_events": client.runtime_events,
    }
    if response.success:
        cache_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    report_json_path.write_text(json.dumps({k: v for k, v in payload.items() if k != "constituents"}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    report_path.write_text(_render_refresh_report(payload, redacted_url), encoding="utf-8")
    payload["output_paths"] = {"sp500_constituents_cache_json": str(cache_path), "sp500_constituents_refresh_report_json": str(report_json_path), "sp500_constituents_refresh_report_md": str(report_path), **{k: str(resolve_path(v)) for k, v in output.items() if isinstance(v, str)}}
    return payload


def _fmp_refresh_client_config(config: dict[str, Any], *, max_fmp_calls: int = 1) -> dict[str, Any]:
    source = config.get("constituent_source", {}) if isinstance(config.get("constituent_source"), dict) else {}
    endpoint = str(source.get("fmp_stable_endpoint", "https://financialmodelingprep.com/stable/sp500-constituent"))
    base_url = endpoint.split("/sp500-constituent", 1)[0].rstrip("/") or "https://financialmodelingprep.com/stable"
    runtime = dict(config.get("provider_runtime", {}) if isinstance(config.get("provider_runtime"), dict) else {})
    runtime["max_retries"] = 0
    return {
        "base_url": base_url,
        "fmp": {"base_url": base_url, "use_stable_endpoints": True, "legacy_endpoints_enabled": False},
        "provider_runtime": runtime,
        "fmp_budget": {
            "enabled": True,
            "max_live_calls_per_run": max_fmp_calls,
            "max_live_calls_per_ticker": max_fmp_calls,
            "prefer_cache": False,
            "stop_when_budget_exhausted": True,
        },
    }


def _extract_constituent_rows(data: Any) -> list[dict[str, Any]]:
    if isinstance(data, list):
        return [row for row in data if isinstance(row, dict)]
    if isinstance(data, dict):
        for key in ("constituents", "data", "results", "items"):
            value = data.get(key)
            if isinstance(value, list):
                return [row for row in value if isinstance(row, dict)]
        if data.get("symbol") or data.get("ticker"):
            return [data]
    raise ValueError("FMP S&P 500 constituent response shape was not recognized")


def _normalize_constituent(row: dict[str, Any], *, source: str) -> SP500Constituent:
    ticker = str(row.get("symbol") or row.get("ticker") or "").strip().upper().replace(".", "-")
    return SP500Constituent(
        ticker=ticker,
        company_name=str(row.get("name") or row.get("companyName") or row.get("company_name") or ticker),
        sector=str(row.get("sector") or row.get("sectorName") or "Unknown"),
        industry=str(row.get("industry") or row.get("subSector") or ""),
        source=source,
        added_date=row.get("dateFirstAdded") or row.get("date_first_added"),
    )


def _render_refresh_report(payload: dict[str, Any], redacted_url: str) -> str:
    status = "passed" if payload.get("fmp_requests_succeeded") else "failed"
    lines = [
        "# S&P 500 Constituent Refresh",
        "",
        f"- Status: {status}",
        f"- Endpoint: {redacted_url}",
        f"- Endpoint family: {payload.get('endpoint_family') or 'stable'}",
        f"- HTTP status: {payload.get('http_status') or 'n/a'}",
        f"- FMP calls made: {payload.get('fmp_calls_made', 0)}",
        f"- FMP calls succeeded: {payload.get('fmp_requests_succeeded', 0)}",
        f"- FMP calls failed: {payload.get('fmp_requests_failed', 0)}",
        f"- Constituents saved: {len(payload.get('constituents', []))}",
        f"- Error type: {payload.get('error_type') or 'n/a'}",
        f"- Errors: {len(payload.get('errors', []))}",
        "",
    ]
    if payload.get("error_sanitized"):
        lines.extend(["## Sanitized Error", "", str(payload.get("error_sanitized")), ""])
    return "\n".join(lines)
