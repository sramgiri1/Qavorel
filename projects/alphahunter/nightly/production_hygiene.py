"""Production hygiene helpers for AlphaHunter reports.

These checks keep test fixture tickers out of local production reports while
still allowing tests to use compact mocked symbols intentionally.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


EXPLICIT_FIXTURE_TICKERS = {
    "TEST",
    "MOCK",
    "MOCKA",
    "MOCKB",
    "MOCKC",
    "MOCKETF",
    "MOCKLOWVOL",
    "MOCKBIG",
    "MOCKPENNY",
}
WARNING_PATH = Path("projects/alphahunter/output/nightly/production_hygiene_warnings.json")


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def normalize_ticker(ticker: Any) -> str:
    return str(ticker or "").strip().strip("\"'`").upper()


def is_fixture_ticker(ticker: Any) -> bool:
    normalized = normalize_ticker(ticker)
    return normalized in EXPLICIT_FIXTURE_TICKERS or normalized.startswith("MOCK")


def fixture_tickers_allowed(config: dict[str, Any] | None = None) -> bool:
    config = config or {}
    if config.get("force_production_hygiene") is True:
        return bool(config.get("allow_fixture_tickers") is True)
    if config.get("allow_fixture_tickers") is True:
        return True
    if os.getenv("ALPHAHUNTER_ALLOW_FIXTURE_TICKERS", "").strip().lower() in {"1", "true", "yes", "on"}:
        return True
    if os.getenv("PYTEST_CURRENT_TEST") or "pytest" in sys.modules:
        return True
    return False


def fixture_ticker_warning(ticker: Any, *, context: str = "production_report") -> dict[str, Any]:
    normalized = normalize_ticker(ticker)
    return {
        "generated_at": utc_now(),
        "ticker": normalized,
        "warning_type": "fixture_ticker_blocked",
        "context": context,
        "reason": f"{normalized} looks like a test fixture ticker and was removed from production output.",
    }


def filter_fixture_records(
    records: list[Any],
    *,
    config: dict[str, Any] | None = None,
    context: str = "production_report",
) -> tuple[list[Any], list[dict[str, Any]]]:
    if fixture_tickers_allowed(config):
        return records, []
    clean: list[Any] = []
    warnings: list[dict[str, Any]] = []
    for record in records:
        ticker = record.get("ticker") if isinstance(record, dict) else getattr(record, "ticker", None)
        if is_fixture_ticker(ticker):
            warnings.append(fixture_ticker_warning(ticker, context=context))
            continue
        clean.append(record)
    return clean, warnings


def contains_fixture_ticker_text(text: str, *, config: dict[str, Any] | None = None) -> list[str]:
    if fixture_tickers_allowed(config):
        return []
    tokens = {normalize_ticker(token) for token in text.replace("<", " ").replace(">", " ").replace("/", " ").split()}
    found = sorted(token for token in tokens if is_fixture_ticker(token))
    return found


def write_hygiene_warnings(warnings: list[dict[str, Any]], path: str | Path = WARNING_PATH) -> Path:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": utc_now(),
        "warning_count": len(warnings),
        "warnings": warnings,
    }
    output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return output
