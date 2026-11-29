"""Persistent triage watchlist memory."""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import resolve_path


def utc_date() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def load_memory(path_value: str | Path) -> list[dict[str, Any]]:
    path = resolve_path(path_value)
    if not path.exists():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        return payload if isinstance(payload, list) else payload.get("watchlist_memory", [])
    except json.JSONDecodeError:
        backup = path.with_name(f"{path.stem}_corrupt_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}{path.suffix}")
        shutil.copy2(path, backup)
        return []


def reset_memory(path_value: str | Path) -> list[str]:
    path = resolve_path(path_value)
    if not path.exists():
        return []
    backup = path.with_name(f"{path.stem}_backup_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}{path.suffix}")
    shutil.copy2(path, backup)
    path.unlink()
    return [str(backup)]


def update_memory(existing: list[dict[str, Any]], candidates: list[dict[str, Any]], bucket_names_by_ticker: dict[str, list[str]], generated_at: str) -> list[dict[str, Any]]:
    by_ticker = {item.get("ticker"): dict(item) for item in existing if item.get("ticker")}
    today = generated_at[:10]
    current_tickers = {candidate["ticker"] for candidate in candidates}
    for candidate in candidates:
        ticker = candidate["ticker"]
        buckets = bucket_names_by_ticker.get(ticker, [])
        record = by_ticker.get(ticker, {})
        first_seen = record.get("first_seen_date") or candidate.get("first_seen_date") or today
        times_top_25 = int(record.get("times_in_top_25", 0)) + (1 if candidate.get("current_rank") and candidate["current_rank"] <= 25 else 0)
        record.update({
            "ticker": ticker,
            "company_name": candidate.get("company_name") or ticker,
            "first_seen_date": first_seen,
            "last_seen_date": today,
            "days_seen": int(record.get("days_seen", 0)) + 1,
            "times_in_top_25": times_top_25,
            "times_in_new_entrants": int(record.get("times_in_new_entrants", 0)) + int("new_entrants" in buckets),
            "times_in_rising_candidates": int(record.get("times_in_rising_candidates", 0)) + int("rising_candidates" in buckets),
            "times_in_confirmed_watchlist": int(record.get("times_in_confirmed_watchlist", 0)) + int("confirmed_watchlist" in buckets),
            "times_in_high_risk": int(record.get("times_in_high_risk", 0)) + int("high_risk" in buckets),
            "highest_brain_v2_score": _max(record.get("highest_brain_v2_score"), candidate.get("brain_v2_score")),
            "latest_brain_v2_score": candidate.get("brain_v2_score"),
            "highest_rank": _best_rank(record.get("highest_rank"), candidate.get("current_rank")),
            "latest_rank": candidate.get("current_rank"),
            "latest_bucket_names": buckets,
            "latest_status": _status_from_buckets(buckets),
        })
        by_ticker[ticker] = record
    for ticker, record in by_ticker.items():
        if ticker not in current_tickers and record.get("latest_status") != "dropped":
            record["latest_status"] = "dropped"
    return sorted(by_ticker.values(), key=lambda item: item.get("ticker", ""))


def write_memory(path_value: str | Path, memory: list[dict[str, Any]]) -> None:
    path = resolve_path(path_value)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(memory, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _status_from_buckets(buckets: list[str]) -> str:
    if "high_risk" in buckets:
        return "high_risk"
    if "data_issue_candidates" in buckets:
        return "data_issue"
    if "cooling_off" in buckets:
        return "cooling"
    if "needs_review" in buckets:
        return "needs_review"
    if "confirmed_watchlist" in buckets:
        return "confirmed"
    return "active"


def _max(a: Any, b: Any) -> float | None:
    values = [float(value) for value in [a, b] if isinstance(value, (int, float))]
    return max(values) if values else None


def _best_rank(a: Any, b: Any) -> int | None:
    values = [int(value) for value in [a, b] if isinstance(value, int)]
    return min(values) if values else None
