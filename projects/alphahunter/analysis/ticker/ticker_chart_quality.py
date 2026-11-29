"""Chart quality checks for ticker-analysis outputs."""

from __future__ import annotations

import argparse
import html
import json
from pathlib import Path
from typing import Any


def validate_ticker_charts(*, ticker: str, base_dir: Path | None = None) -> dict[str, Any]:
    symbol = _safe_symbol(ticker)
    root = base_dir or Path("projects/alphahunter/output/analysis/ticker") / symbol
    payload_path = root / "latest_ticker_analysis.json"
    errors: list[str] = []
    warnings: list[str] = []
    if not payload_path.exists():
        return _write_result(root, symbol, {"status": "failed", "errors": ["ticker_analysis_json_missing"], "warnings": []})
    data = json.loads(payload_path.read_text(encoding="utf-8"))
    tearsheet = data.get("tearsheet", {}) if isinstance(data.get("tearsheet"), dict) else {}
    if not Path(str(tearsheet.get("path") or "")).exists():
        errors.append("combined_tearsheet_file_missing")
    metadata = tearsheet.get("metadata", {})
    for key in ["has_header", "has_ticker", "has_generated_at", "has_price_panel", "has_fibonacci_panel", "has_rsi_panel", "has_relative_strength_panel", "has_sentiment_panel", "has_risk_panel", "standalone_readable"]:
        if metadata.get(key) is not True:
            errors.append(f"tearsheet_metadata_missing_{key}")
    charts = data.get("charts", {}).get("charts", []) if isinstance(data.get("charts"), dict) else []
    for chart in charts:
        path = Path(str(chart.get("path") or ""))
        if not path.exists():
            errors.append(f"{chart.get('name')}:chart_file_missing")
            continue
        if path.suffix.lower() != ".png":
            errors.append(f"{chart.get('name')}:chart_not_png")
        meta = chart.get("metadata", {})
        for key in ["title", "data_source", "has_visible_title", "has_axis_labels", "has_legend", "has_source_footer", "standalone_readable"]:
            if not meta.get(key):
                errors.append(f"{chart.get('name')}:{key}_missing")
        if path.stat().st_size < 1000:
            warnings.append(f"{chart.get('name')}:chart_file_small")
    return _write_result(root, symbol, {"status": "failed" if errors else "warnings" if warnings else "passed", "errors": errors, "warnings": warnings})


def _write_result(root: Path, symbol: str, payload: dict[str, Any]) -> dict[str, Any]:
    root.mkdir(parents=True, exist_ok=True)
    json_path = root / "latest_ticker_chart_quality.json"
    html_path = root / "latest_ticker_chart_quality.html"
    payload = {"ticker": symbol, **payload, "json": str(json_path), "html": str(html_path)}
    json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    html_path.write_text(_html(payload), encoding="utf-8")
    return payload


def _html(payload: dict[str, Any]) -> str:
    errors = "".join(f"<li>{html.escape(str(item))}</li>" for item in payload.get("errors", [])) or "<li>None</li>"
    warnings = "".join(f"<li>{html.escape(str(item))}</li>" for item in payload.get("warnings", [])) or "<li>None</li>"
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Ticker Chart Quality</title>"
        "<style>body{font-family:Arial,sans-serif;margin:24px;color:#111827}.bad{color:#b91c1c}.warn{color:#92400e}</style></head><body>"
        f"<h1>Qavorel Ticker Chart Quality - {html.escape(str(payload.get('ticker')))}</h1>"
        f"<p>Status: <strong>{html.escape(str(payload.get('status')))}</strong></p><h2 class='bad'>Errors</h2><ul>{errors}</ul><h2 class='warn'>Warnings</h2><ul>{warnings}</ul></body></html>"
    )


def _safe_symbol(value: Any) -> str:
    return "".join(ch for ch in str(value or "UNKNOWN").upper() if ch.isalnum() or ch in {"-", "."}) or "UNKNOWN"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate Qavorel ticker-analysis chart quality.")
    parser.add_argument("--ticker", required=True)
    args = parser.parse_args(argv)
    payload = validate_ticker_charts(ticker=args.ticker)
    print(f"Qavorel ticker chart quality: {payload.get('status')}")
    print(payload.get("html"))
    return 0 if payload.get("status") in {"passed", "warnings"} else 2


if __name__ == "__main__":
    raise SystemExit(main())
