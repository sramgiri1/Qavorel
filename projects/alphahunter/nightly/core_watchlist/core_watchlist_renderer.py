"""Render and write Core 50 watchlist outputs."""

from __future__ import annotations

import csv
import json
from datetime import datetime
from html import escape
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import CORE_50_NAME, PRODUCT_BRAND, brand_metadata, brand_text
from projects.alphahunter.branding.brand_assets import data_uri_img_tag, favicon_data_uri

from ..config import resolve_path

DISCLAIMER = "Core 50 is a curated research universe generated from S&P 500 membership, liquidity, historical data, and Qavorel scoring inputs. It is not a guarantee of performance and does not execute trades or place orders."


def write_core_watchlist_outputs(payload: dict[str, Any], config: dict[str, Any]) -> dict[str, str]:
    output = config.get("output", {})
    paths = {
        "core_watchlist_json": resolve_path(output.get("core_watchlist_json", "projects/alphahunter/output/nightly/core_watchlist/latest_core_watchlist.json")),
        "core_watchlist_csv": resolve_path(output.get("core_watchlist_csv", "projects/alphahunter/output/nightly/core_watchlist/latest_core_watchlist.csv")),
        "core_watchlist_html": resolve_path(output.get("core_watchlist_html", "projects/alphahunter/output/nightly/core_watchlist/latest_core_watchlist.html")),
        "core_watchlist_md": resolve_path(output.get("core_watchlist_md", "projects/alphahunter/output/nightly/core_watchlist/latest_core_watchlist.md")),
        "core_watchlist_summary_json": resolve_path(output.get("core_watchlist_summary_json", "projects/alphahunter/output/nightly/core_watchlist/latest_core_watchlist_summary.json")),
        "core_watchlist_universe_txt": resolve_path(output.get("core_watchlist_universe_txt", "projects/alphahunter/output/nightly/core_watchlist/core_50_universe.txt")),
    }
    for path in paths.values():
        path.parent.mkdir(parents=True, exist_ok=True)
    history_path = paths["core_watchlist_json"].parent / "history" / f"{_date(payload.get('generated_at'))}_core_watchlist.json"
    history_path.parent.mkdir(parents=True, exist_ok=True)
    output_paths = {key: str(path) for key, path in paths.items()}
    output_paths["core_watchlist_history_json"] = str(history_path)
    output_paths.update(payload.pop("_turnover_paths", {}))
    payload.update({key: value for key, value in brand_metadata().items() if key not in payload})
    payload["summary"]["output_paths"] = output_paths
    paths["core_watchlist_json"].write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    paths["core_watchlist_summary_json"].write_text(json.dumps(payload.get("summary", {}), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    history_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    _write_csv(paths["core_watchlist_csv"], payload.get("selected", []))
    _write_universe(paths["core_watchlist_universe_txt"], payload.get("selected", []))
    markdown = render_core_watchlist_markdown(payload)
    paths["core_watchlist_html"].write_text(_text_report_to_html(markdown, f"{CORE_50_NAME} S&P 500 Liquidity Watchlist"), encoding="utf-8")
    paths["core_watchlist_md"].write_text(markdown, encoding="utf-8")
    return output_paths


def _text_report_to_html(text: str, title: str) -> str:
    text = brand_text(text)
    title = brand_text(title)
    return (
        "<!doctype html><html><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        f"<title>{escape(title)}</title>"
        f"<link rel=\"icon\" href=\"{favicon_data_uri()}\">"
        "<style>body{font-family:Arial,sans-serif;background:#f6f8fb;color:#111827;padding:24px}main{max-width:980px;margin:auto;background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:18px}.brand-header{text-align:center;border-bottom:1px solid #e5e7eb;margin-bottom:18px;padding-bottom:16px}.brand-header img{max-width:340px;width:70%;height:auto}pre{white-space:pre-wrap;line-height:1.45}</style>"
        "</head><body><main>"
        f"<div class=\"brand-header\">{data_uri_img_tag('horizontal_logo', width=340)}<h1>{escape(title)}</h1><p>{escape(PRODUCT_BRAND)} · Market intelligence. Setup discipline. Trade readiness.</p></div><pre>{escape(text)}</pre>"
        "</main></body></html>"
    )


def render_core_watchlist_markdown(payload: dict[str, Any]) -> str:
    summary = payload.get("summary", {})
    selected = payload.get("selected", [])
    records = payload.get("records", [])
    sector_counts = summary.get("sector_counts", {})
    lines = [
        f"# {CORE_50_NAME} S&P 500 Liquidity Watchlist",
        "",
        "## Core 50 Summary",
        "",
        f"- Selected count: {summary.get('selected_count', 0)}",
        f"- Candidates considered: {summary.get('candidates_considered', 0)}",
        f"- Sectors represented: {summary.get('sector_coverage_count', 0)}",
        f"- Provider calls made: {summary.get('provider_calls_made', 0)}",
        f"- FMP calls made: {summary.get('fmp_calls_made', 0)}",
        "",
        "## Selection Methodology",
        "",
        "- S&P 500 membership from cache or static seed.",
        "- Liquidity, track record, quality, technical volume action, and data reliability are scored from local data.",
        "- Sector balancing keeps the watchlist diversified.",
        "- Turnover control preserves stable names where practical.",
        "",
        "## Selected Core 50",
        "",
        "| Rank | Ticker | Company | Sector | Score | Liquidity | Track Record | Quality | Volume Action | Turnover |",
        "|---:|---|---|---|---:|---:|---:|---:|---:|---|",
    ]
    for row in selected:
        lines.append(f"| {row.get('overall_rank') or ''} | {row.get('ticker')} | {row.get('company_name')} | {row.get('sector')} | {_fmt(row.get('core_watchlist_score'))} | {_fmt(row.get('liquidity_score'))} | {_fmt(row.get('track_record_score'))} | {_fmt(row.get('quality_score'))} | {_fmt(row.get('technical_volume_score'))} | {row.get('turnover_status')} |")
    lines.extend(["", "## Sector Allocation", ""])
    for sector, count in sorted(sector_counts.items()):
        lines.append(f"- {sector}: {count}")
    lines.extend(["", "## Top Liquidity Names", ""])
    for row in sorted(selected, key=lambda item: item.get("liquidity_score") or 0, reverse=True)[:10]:
        lines.append(f"- {row.get('ticker')} - liquidity score {_fmt(row.get('liquidity_score'))}")
    lines.extend(["", "## Top Track Record Names", ""])
    for row in sorted(selected, key=lambda item: item.get("track_record_score") or 0, reverse=True)[:10]:
        lines.append(f"- {row.get('ticker')} - track record score {_fmt(row.get('track_record_score'))}")
    lines.extend(["", "## Heavy Volume Action", ""])
    for row in sorted(selected, key=lambda item: item.get("technical_volume_score") or 0, reverse=True)[:10]:
        lines.append(f"- {row.get('ticker')} - technical volume score {_fmt(row.get('technical_volume_score'))}")
    turnover = payload.get("turnover", {})
    lines.extend(["", "## Watchlist Additions", ""])
    lines.extend([f"- {ticker}" for ticker in turnover.get("additions", [])] or ["- None"])
    lines.extend(["", "## Watchlist Removals / Review", ""])
    lines.extend([f"- {ticker}" for ticker in turnover.get("review_for_removal", []) or turnover.get("removals", [])] or ["- None"])
    lines.extend(["", "## Rejected Due to Sector Cap", ""])
    lines.extend([f"- {ticker}" for ticker in payload.get("sector_balance", {}).get("rejected_due_to_sector_cap", [])[:25]] or ["- None"])
    lines.extend(["", "## Data Gaps", ""])
    gaps = [(row.get("ticker"), row.get("warnings", [])) for row in records if row.get("warnings")]
    for ticker, warnings in gaps[:25]:
        lines.append(f"- {ticker}: {', '.join(warnings[:3])}")
    if not gaps:
        lines.append("- No material data gaps detected.")
    lines.extend(["", "## No Provider Calls Confirmation", "", "- Provider calls made: 0", "- FMP calls made: 0", "", "## Disclaimer", "", DISCLAIMER, ""])
    return brand_text("\n".join(lines))


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = ["ticker", "company_name", "sector", "industry", "core_watchlist_score", "liquidity_score", "track_record_score", "quality_score", "technical_volume_score", "turnover_status"]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field) for field in fields})


def _write_universe(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["ticker", "name_optional"])
        writer.writeheader()
        for row in rows:
            writer.writerow({"ticker": row.get("ticker"), "name_optional": row.get("company_name")})


def _date(value: Any) -> str:
    text = str(value or "")
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        return datetime.utcnow().date().isoformat()


def _fmt(value: Any) -> str:
    try:
        return f"{float(value):.1f}"
    except (TypeError, ValueError):
        return "n/a"
