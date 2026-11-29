"""Lightweight scanner memory for Brain v2."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import resolve_path


def update_watchlist_state(candidates: list[dict[str, Any]], brain_config: dict[str, Any], generated_at: str, top_n: int) -> Path:
    directory = resolve_path(brain_config.get("history", {}).get("state_dir", "projects/alphahunter/output/nightly/state"))
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "watchlist_state.json"
    previous = _load(path)
    current_top = {candidate["ticker"] for candidate in candidates[:top_n]}
    next_state = dict(previous)
    for rank, candidate in enumerate(candidates, start=1):
        ticker = candidate["ticker"]
        brain = candidate.get("brain_v2", {})
        existing = next_state.get(ticker, {})
        first_seen = existing.get("first_seen_date") or generated_at[:10]
        times = int(existing.get("times_in_top_25", 0)) + (1 if ticker in current_top else 0)
        highest_rank = min([value for value in [existing.get("highest_rank_seen"), rank] if isinstance(value, int)] or [rank])
        highest_score = max([value for value in [existing.get("highest_score_seen"), brain.get("brain_v2_score")] if isinstance(value, (int, float))] or [0])
        next_state[ticker] = {
            "ticker": ticker,
            "first_seen_date": first_seen,
            "last_seen_date": generated_at[:10],
            "times_in_top_25": times,
            "highest_rank_seen": highest_rank,
            "highest_score_seen": highest_score,
            "latest_score": candidate.get("score"),
            "latest_brain_v2_score": brain.get("brain_v2_score"),
            "latest_rank": rank,
            "latest_risk_flags": candidate.get("risk_flags", []),
            "latest_tailwind": candidate.get("tailwind", {}).get("category"),
            "status": "active_top_25" if ticker in current_top else "active_watchlist",
        }
    for ticker, item in list(next_state.items()):
        if ticker not in {candidate["ticker"] for candidate in candidates}:
            item["status"] = "dropped"
    path.write_text(json.dumps({"generated_at": generated_at, "watchlist": list(next_state.values())}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def _load(path: Path) -> dict[str, dict[str, Any]]:
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return {item["ticker"]: item for item in payload.get("watchlist", []) if item.get("ticker")}

