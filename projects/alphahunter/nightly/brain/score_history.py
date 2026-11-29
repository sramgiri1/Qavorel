"""Score history persistence for Brain v2."""

from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from ..config import resolve_path


def state_dir(brain_config: dict[str, Any]) -> Path:
    directory = resolve_path(brain_config.get("history", {}).get("state_dir", "projects/alphahunter/output/nightly/state"))
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def history_dir(brain_config: dict[str, Any]) -> Path:
    directory = resolve_path(brain_config.get("history", {}).get("history_dir", "projects/alphahunter/output/nightly/history"))
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def reset_state(brain_config: dict[str, Any]) -> None:
    directory = state_dir(brain_config)
    for name in ["latest_state.json", "previous_state.json", "watchlist_state.json"]:
        path = directory / name
        if path.exists():
            path.unlink()


def load_previous_state(brain_config: dict[str, Any]) -> dict[str, Any]:
    path = state_dir(brain_config) / "latest_state.json"
    if not path.exists():
        return {}
    try:
        with path.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)
    except json.JSONDecodeError:
        return {}
    return {item["ticker"]: item for item in payload.get("candidates", []) if item.get("ticker")}


def annotate_history(candidates: list[dict[str, Any]], previous: dict[str, Any], top_n: int, threshold: float) -> list[dict[str, Any]]:
    previous_top = {ticker for ticker, item in previous.items() if item.get("previous_brain_v2_rank", item.get("previous_rank", 999999)) <= top_n}
    for candidate in candidates:
        ticker = candidate["ticker"]
        prior = previous.get(ticker)
        brain = candidate.setdefault("brain_v2", {})
        if prior:
            prior_score = prior.get("previous_score")
            prior_brain_score = prior.get("previous_brain_v2_score")
            brain["previous_rank"] = prior.get("previous_brain_v2_rank") or prior.get("previous_rank")
            brain["score_change"] = _delta(candidate.get("score"), prior_score)
            brain["brain_score_change"] = _delta(brain.get("brain_v2_score"), prior_brain_score)
            brain["rank_change"] = _rank_delta(brain.get("brain_v2_rank"), brain.get("previous_rank"))
            brain["first_seen_date"] = prior.get("first_seen_date") or prior.get("previous_run_date")
            brain["days_in_watchlist"] = prior.get("days_in_watchlist", 0) + 1
            brain["new_entrant"] = ticker not in previous_top and brain.get("brain_v2_rank", 999999) <= top_n
            brain["dropped_from_previous_top_25"] = False
        else:
            brain["previous_rank"] = None
            brain["score_change"] = None
            brain["brain_score_change"] = None
            brain["rank_change"] = None
            brain["first_seen_date"] = None
            brain["days_in_watchlist"] = 1
            brain["new_entrant"] = brain.get("brain_v2_rank", 999999) <= top_n
            brain["dropped_from_previous_top_25"] = False
            brain.setdefault("history_note", "first_run_no_history" if not previous else "new_ticker")
        brain["score_gainer"] = isinstance(brain.get("score_change"), (int, float)) and brain["score_change"] >= threshold
    return candidates


def write_history_and_state(candidates: list[dict[str, Any]], generated_at: str, brain_config: dict[str, Any]) -> dict[str, Path]:
    h_dir = history_dir(brain_config)
    s_dir = state_dir(brain_config)
    run_date = _run_date(generated_at)
    history_path = h_dir / f"{run_date}_scanner_results.json"
    latest_path = s_dir / "latest_state.json"
    previous_path = s_dir / "previous_state.json"
    if latest_path.exists():
        shutil.copyfile(latest_path, previous_path)
    elif not previous_path.exists():
        previous_path.write_text(json.dumps({"generated_at": None, "candidates": []}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    state = {
        "generated_at": generated_at,
        "candidates": [_state_item(candidate, generated_at) for candidate in candidates],
    }
    history_path.write_text(json.dumps({"generated_at": generated_at, "candidates": candidates}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    latest_path.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return {
        "history_snapshot": history_path,
        "latest_state": latest_path,
        "previous_state": previous_path,
    }


def _state_item(candidate: dict[str, Any], generated_at: str) -> dict[str, Any]:
    brain = candidate.get("brain_v2", {})
    return {
        "ticker": candidate["ticker"],
        "previous_score": candidate.get("score"),
        "previous_brain_v2_score": brain.get("brain_v2_score"),
        "previous_rank": brain.get("current_rank"),
        "previous_brain_v2_rank": brain.get("brain_v2_rank"),
        "previous_confidence": candidate.get("confidence"),
        "previous_run_date": generated_at,
        "previous_tailwind": candidate.get("tailwind", {}).get("category"),
        "previous_risk_flags": candidate.get("risk_flags", []),
        "first_seen_date": brain.get("first_seen_date") or _run_date(generated_at),
        "days_in_watchlist": brain.get("days_in_watchlist", 1),
    }


def _delta(current: Any, prior: Any) -> float | None:
    if isinstance(current, (int, float)) and isinstance(prior, (int, float)):
        return round(float(current) - float(prior), 2)
    return None


def _rank_delta(current: Any, prior: Any) -> int | None:
    if isinstance(current, int) and isinstance(prior, int):
        return prior - current
    return None


def _run_date(generated_at: str) -> str:
    try:
        return datetime.fromisoformat(generated_at.replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        return generated_at[:10]
