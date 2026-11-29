"""E*TRADE market data endpoints and safe quote CLI."""

from __future__ import annotations

import argparse
import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import PREVIEW_DESK_NAME
from projects.alphahunter.branding.brand_assets import data_uri_img_tag, favicon_data_uri
from projects.alphahunter.broker.broker_redaction import redact

from .etrade_config import credentials_from_env, load_etrade_config
from .etrade_http import ETradeHttpClient
from .etrade_token_store import load_token

OUT = Path("projects/alphahunter/output/broker/etrade/market_data")


def get_quotes(
    client: Any,
    symbols: list[str],
    *,
    detail_flag: str = "ALL",
    require_earnings_date: bool = False,
) -> Any:
    joined = ",".join(symbol.upper() for symbol in symbols if symbol)
    return client.request(
        "GET",
        f"/v1/market/quote/{joined}.json",
        params={
            "detailFlag": str(detail_flag or "ALL").upper(),
            "requireEarningsDate": str(bool(require_earnings_date)).lower(),
        },
    ).data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Native E*TRADE market data")
    parser.add_argument("--sandbox", action="store_true", help="Use E*TRADE sandbox base URL.")
    parser.add_argument("--production", action="store_true", help="Use E*TRADE production base URL.")
    parser.add_argument("--quote", action="append", default=[], help="Ticker symbol or comma-separated ticker list.")
    parser.add_argument("--quote-file", help="File containing ticker symbols separated by commas, whitespace, or newlines.")
    parser.add_argument("--detail-flag", default="ALL", choices=["ALL", "FUNDAMENTAL", "INTRADAY", "OPTIONS", "WEEK_52", "MF_DETAIL"])
    parser.add_argument("--require-earnings-date", action="store_true")
    parser.add_argument("--batch-size", type=int, default=25)
    parser.add_argument("--config")
    args = parser.parse_args(argv)

    config = load_etrade_config(args.config)
    if args.production:
        config["environment"] = "production"
    elif args.sandbox:
        config["environment"] = "sandbox"

    symbols = _parse_symbols(args.quote, quote_file=args.quote_file)
    payload = run_quote(
        symbols,
        config=config,
        detail_flag=args.detail_flag,
        require_earnings_date=bool(args.require_earnings_date),
        batch_size=int(args.batch_size or 25),
    )
    write_quote_outputs(payload)
    print(_status_line(payload))
    return 0 if payload.get("status") == "succeeded" else 2


def run_quote(
    symbols: list[str],
    *,
    config: dict[str, Any] | None = None,
    client: Any | None = None,
    detail_flag: str = "ALL",
    require_earnings_date: bool = False,
    batch_size: int = 25,
) -> dict[str, Any]:
    cfg = config or load_etrade_config()
    creds = credentials_from_env(str(cfg.get("environment", "sandbox")))
    token = load_token(config=cfg)
    payload: dict[str, Any] = {
        "generated_at": _utc_now(),
        "broker": "etrade",
        "environment": cfg.get("environment", "sandbox"),
        "symbols": symbols,
        "detail_flag": str(detail_flag or "ALL").upper(),
        "require_earnings_date": bool(require_earnings_date),
        "batch_size": int(batch_size or 25),
        "credentials_present": bool(creds.get("consumer_key") and creds.get("consumer_secret")),
        "token_present": token is not None,
        "tokens_redacted": True,
        "status": "blocked",
        "warnings": [],
        "errors": [],
    }
    if not symbols:
        payload.update({"status": "failed", "message": "No quote symbol was provided."})
        return payload
    if not payload["credentials_present"]:
        payload.update({"status": "blocked_missing_credentials", "message": "E*TRADE consumer key/secret are not configured."})
        return payload
    if token is None:
        payload.update({"status": "blocked_missing_token", "message": "No stored OAuth token found. Run sandbox login and verifier exchange first."})
        return payload
    if token.environment != cfg.get("environment"):
        payload["warnings"].append(f"Stored token environment is {token.environment}; requested environment is {cfg.get('environment')}.")
    if getattr(token, "token_type", "access_token") != "access_token":
        payload.update({"status": "blocked_request_token", "message": "Stored OAuth token is a request token; complete verifier exchange first."})
        return payload
    active_client = client or ETradeHttpClient(cfg, token=token)
    quote_rows: list[Any] = []
    batch_count = 0
    try:
        for batch in _chunks(symbols, max(1, min(int(batch_size or 25), 50))):
            batch_count += 1
            response = get_quotes(
                active_client,
                batch,
                detail_flag=str(detail_flag or "ALL").upper(),
                require_earnings_date=bool(require_earnings_date),
            )
            quote_rows.append(response)
        payload.update({"status": "succeeded", "message": "Quote loaded.", "batch_count": batch_count, "quotes": quote_rows[0] if len(quote_rows) == 1 else quote_rows})
    except Exception as exc:
        payload.update({"status": "failed", "message": "Quote request failed."})
        payload["errors"].append(f"{type(exc).__name__}: {exc}")
    return redact(payload)


def write_quote_outputs(payload: dict[str, Any]) -> dict[str, str]:
    OUT.mkdir(parents=True, exist_ok=True)
    json_path = OUT / "latest_quotes.json"
    html_path = OUT / "latest_quotes.html"
    safe_payload = redact(payload)
    json_path.write_text(json.dumps(safe_payload, indent=2, sort_keys=True), encoding="utf-8")
    rows = "".join(
        f"<tr><th>{html.escape(str(key))}</th><td><pre>{html.escape(json.dumps(value, indent=2, sort_keys=True) if isinstance(value, (dict, list)) else str(value))}</pre></td></tr>"
        for key, value in safe_payload.items()
    )
    html_path.write_text(
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>{html.escape(PREVIEW_DESK_NAME)} E*TRADE Quotes</title>"
        f"<link rel='icon' href='{favicon_data_uri()}'>"
        "<style>body{font-family:Arial,sans-serif;color:#111827;margin:28px}.brand{display:flex;gap:10px;align-items:center}.brand img{width:48px;height:auto}table{border-collapse:collapse;width:100%}th,td{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left;vertical-align:top}pre{white-space:pre-wrap;margin:0}</style>"
        "</head><body>"
        f"<div class='brand'>{data_uri_img_tag('icon_mark', width=48)}<h1>{html.escape(PREVIEW_DESK_NAME)} E*TRADE Quotes</h1></div><table>{rows}</table></body></html>",
        encoding="utf-8",
    )
    return {"quotes_json": str(json_path), "quotes_html": str(html_path)}


def _parse_symbols(values: list[str], *, quote_file: str | None = None) -> list[str]:
    symbols: list[str] = []
    if quote_file:
        try:
            text = Path(quote_file).read_text(encoding="utf-8")
            values = [*values, text]
        except OSError:
            values = [*values]
    for value in values:
        for part in str(value).replace(";", ",").replace("\n", ",").replace("\t", ",").replace(" ", ",").split(","):
            symbol = part.strip().upper()
            if symbol and symbol not in symbols:
                symbols.append(symbol)
    return symbols


def _chunks(values: list[str], size: int) -> list[list[str]]:
    return [values[index : index + size] for index in range(0, len(values), size)]


def _status_line(payload: dict[str, Any]) -> str:
    symbols = ",".join(payload.get("symbols") or [])
    return f"E*TRADE market data: {payload.get('status')} ({symbols}) - {payload.get('message', '')}".rstrip()


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


if __name__ == "__main__":
    raise SystemExit(main())
