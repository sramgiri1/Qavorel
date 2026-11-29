"""Local file source loading for M9 universe management."""

from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Any

from ..config import resolve_path


def normalize_ticker(ticker: str) -> str:
    return re.sub(r"\s+", "", (ticker or "").strip().upper())


def load_source_records(config: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, dict[str, Any]], dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    inputs = config.get("input_files", {})
    records: list[dict[str, Any]] = []
    duplicate_rows: list[dict[str, Any]] = []
    seen_sources: dict[str, list[str]] = {}
    for key in ("base_seed_csv", "expanded_seed_csv"):
        path_value = inputs.get(key)
        if not path_value:
            continue
        source_name = key.replace("_csv", "")
        for row in _read_csv(path_value):
            ticker = normalize_ticker(row.get("ticker", ""))
            source = row.get("source") or source_name
            record = {
                "ticker": row.get("ticker", ""),
                "normalized_ticker": ticker,
                "company_name": row.get("name_optional", "") or row.get("company_name", ""),
                "source": source,
                "notes": row.get("notes", ""),
                "manually_included": False,
                "manually_excluded": False,
                "persistent_exclusion": False,
            }
            records.append(record)
            if ticker:
                seen_sources.setdefault(ticker, []).append(source)
                if len(seen_sources[ticker]) > 1:
                    duplicate_rows.append({"ticker": ticker, "sources": list(seen_sources[ticker])})
    manual_include = _load_manual_map(inputs.get("manual_include_csv"), "manual_include")
    manual_exclude = _load_manual_map(inputs.get("manual_exclude_csv"), "manual_exclude")
    persistent = _load_manual_map(inputs.get("persistent_exclusions_csv"), "persistent_exclusion")
    for ticker, row in manual_include.items():
        records.append({
            "ticker": ticker,
            "normalized_ticker": ticker,
            "company_name": row.get("name_optional", ""),
            "source": "manual_include",
            "notes": row.get("notes", ""),
            "manually_included": True,
            "manually_excluded": False,
            "persistent_exclusion": False,
        })
    deduped: dict[str, dict[str, Any]] = {}
    for record in records:
        ticker = record.get("normalized_ticker", "")
        if not ticker:
            continue
        existing = deduped.get(ticker)
        if not existing:
            deduped[ticker] = dict(record)
        else:
            existing["source"] = _combine(existing.get("source", ""), record.get("source", ""))
            existing["notes"] = _combine(existing.get("notes", ""), record.get("notes", ""))
            existing["manually_included"] = bool(existing.get("manually_included") or record.get("manually_included"))
    for ticker, record in deduped.items():
        if ticker in manual_include:
            record["manually_included"] = True
            record["notes"] = _combine(record.get("notes", ""), manual_include[ticker].get("notes", ""))
        if ticker in manual_exclude:
            record["manually_excluded"] = True
        if ticker in persistent:
            record["persistent_exclusion"] = True
    return list(deduped.values()), duplicate_rows, manual_include, manual_exclude, persistent


def _read_csv(path_value: str | Path | None) -> list[dict[str, str]]:
    if not path_value:
        return []
    path = resolve_path(path_value)
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8", newline="") as handle:
        return [dict(row) for row in csv.DictReader(handle)]


def _load_manual_map(path_value: str | Path | None, source: str) -> dict[str, dict[str, str]]:
    output = {}
    for row in _read_csv(path_value):
        ticker = normalize_ticker(row.get("ticker", ""))
        if ticker:
            output[ticker] = {**row, "source": source}
    return output


def _combine(left: str, right: str) -> str:
    values = [value for value in (left, right) if value]
    seen = []
    for value in values:
        for part in str(value).split(";"):
            part = part.strip()
            if part and part not in seen:
                seen.append(part)
    return ";".join(seen)

