"""Universe seed cleanup diagnostics."""

from __future__ import annotations

import csv
import re
from collections import Counter
from pathlib import Path
from typing import Any

from ..config import resolve_path
from .calibration_types import UniverseDiagnostic

TICKER_RE = re.compile(r"^[A-Z][A-Z0-9.-]{0,9}$")


def build_universe_diagnostics(config: dict[str, Any], latest_report: dict[str, Any], run_log: dict[str, Any]) -> list[UniverseDiagnostic]:
    path = resolve_path(config.get("input_files", {}).get("universe_seed_csv", "projects/alphahunter/nightly/config/universe_seed.csv"))
    rows = _read_seed(path)
    diagnostics: list[UniverseDiagnostic] = []
    tickers = [row.get("ticker", "").strip().upper() for row in rows]
    counts = Counter(ticker for ticker in tickers if ticker)
    for index, ticker in enumerate(tickers, start=2):
        if not ticker:
            diagnostics.append(UniverseDiagnostic("blank", "blank_ticker", [f"CSV row {index}"], "medium", "review"))
            continue
        if not TICKER_RE.match(ticker):
            diagnostics.append(UniverseDiagnostic(ticker, "invalid_ticker_format", [f"CSV row {index}"], "medium", "review"))
        if counts[ticker] > 1:
            diagnostics.append(UniverseDiagnostic(ticker, "duplicate_ticker", [f"{counts[ticker]} occurrences in seed file"], "low", "review"))
    failure_counts = Counter(item.get("ticker") for item in run_log.get("failures", []) if item.get("ticker"))
    for ticker, count in failure_counts.items():
        diagnostics.append(UniverseDiagnostic(ticker, "data_fetch_failure", [f"{count} failure(s) in latest run"], "medium", "needs_more_data"))
    for item in latest_report.get("filtered_out", []):
        ticker = item.get("ticker", "")
        failures = item.get("filter_failures", [])
        if "average_dollar_volume_30d_below_min_or_missing" in failures:
            diagnostics.append(UniverseDiagnostic(ticker, "liquidity_filter_exclusion", failures, "medium", "review"))
        if "market_cap_below_min" in failures or "market_cap_above_max" in failures:
            diagnostics.append(UniverseDiagnostic(ticker, "market_cap_filter_exclusion", failures, "medium", "review"))
        if "insufficient_price_history" in failures:
            diagnostics.append(UniverseDiagnostic(ticker, "missing_price_history", failures, "medium", "needs_more_data"))
    low_quality = [
        item.get("ticker")
        for item in latest_report.get("all_scored_candidates", [])
        if item.get("signals", {}).get("provider_quality_band") in {"low", "very_low"}
    ]
    for ticker in low_quality:
        diagnostics.append(UniverseDiagnostic(ticker, "very_low_data_quality", ["provider quality band low or very_low"], "medium", "needs_more_data"))
    return diagnostics


def _read_seed(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))

