"""Historical S&P 500 membership reconstructed from the bundled change log."""

from __future__ import annotations

import ast
import csv
from pathlib import Path

from projects.alphahunter.nightly.config import NIGHTLY_DIR
from projects.alphahunter.nightly.core_watchlist.sp500_constituents import BUNDLED_SP500_PATH
import json


CHANGES_PATH = NIGHTLY_DIR / "config" / "sp500_changes_since_1996.csv"


def current_constituents() -> list[str]:
    payload = json.loads(BUNDLED_SP500_PATH.read_text(encoding="utf-8"))
    return [str(row.get("symbol") or "").upper() for row in payload.get("constituents", []) if row.get("symbol")]


def load_changes() -> list[dict[str, object]]:
    rows = []
    with CHANGES_PATH.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            rows.append(
                {
                    "date": str(row.get("date") or "")[:10],
                    "added": _tickers(row.get("added_tickers")),
                    "removed": _tickers(row.get("removed_tickers")),
                }
            )
    rows.sort(key=lambda item: str(item["date"]))
    return rows


def constituents_as_of(as_of: str) -> list[str]:
    members = set(current_constituents())
    for change in reversed(load_changes()):
        if str(change["date"]) <= as_of:
            break
        for ticker in change["added"]:
            members.discard(ticker)
        for ticker in change["removed"]:
            members.add(ticker)
    return sorted(members)


def _tickers(value: object) -> list[str]:
    text = str(value or "").strip()
    if not text or text.lower() == "nan":
        return []
    try:
        parsed = ast.literal_eval(text)
    except Exception:
        return [text.upper()]
    if isinstance(parsed, str):
        return [parsed.upper()]
    return [str(item).upper() for item in parsed if str(item).strip()]
