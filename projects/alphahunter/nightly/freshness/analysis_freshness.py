"""Write candidate freshness for the S&P/emerging analysis universe."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import resolve_path
from ..core_watchlist.provider_cache_loader import load_provider_cache
from ..daily_bar_freshness import daily_bar_is_fresh, latest_complete_bar_date, latest_completed_session, sanitize_price_history

FRESHNESS_JSON = "projects/alphahunter/output/nightly/freshness/latest_freshness.json"
ANALYSIS_UNIVERSE_JSON = "projects/alphahunter/output/nightly/core_watchlist/latest_analysis_universe.json"


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def write_analysis_freshness(
    *,
    analysis_universe_path: str | Path | None = None,
    cache_dir: str | Path | None = None,
    output_path: str | Path | None = None,
) -> dict[str, Any]:
    universe_path = resolve_path(analysis_universe_path or ANALYSIS_UNIVERSE_JSON)
    payload = {}
    if universe_path.exists():
        try:
            loaded = json.loads(universe_path.read_text(encoding="utf-8"))
            payload = loaded if isinstance(loaded, dict) else {}
        except Exception:
            payload = {}
    rows = payload.get("candidates") or payload.get("top_25") or []
    session = latest_completed_session().isoformat()
    candidate_freshness: list[dict[str, Any]] = []
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        ticker = str(row.get("ticker") or "").upper()
        if not ticker:
            continue
        data, cache_path = load_provider_cache(ticker, cache_dir)
        history = sanitize_price_history(data.get("price_history") if isinstance(data.get("price_history"), list) else [], fallback_close=_num(data.get("latest_price")))
        latest_date = latest_complete_bar_date(history)
        fresh = bool(latest_date) and daily_bar_is_fresh(latest_date) and not data.get("stale")
        candidate_freshness.append(
            {
                "ticker": ticker,
                "price_stale": not fresh,
                "stale_critical_data": not fresh,
                "stale_flags": [] if fresh else ["price_stale"],
                "price_freshness": "fresh" if fresh else "stale",
                "freshness_status": "fresh" if fresh else "stale",
                "latest_bar_date": latest_date,
                "expected_session": session,
                "provider_cache": cache_path,
            }
        )
    result = {
        "generated_at": utc_now(),
        "expected_session": session,
        "candidate_freshness": candidate_freshness,
        "freshness": candidate_freshness,
        "summary": {
            "candidate_count": len(candidate_freshness),
            "fresh_count": sum(1 for row in candidate_freshness if not row["price_stale"]),
            "stale_count": sum(1 for row in candidate_freshness if row["price_stale"]),
        },
    }
    target = resolve_path(output_path or FRESHNESS_JSON)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return result


def _num(value: Any) -> float | None:
    try:
        if value in {None, ""}:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None
