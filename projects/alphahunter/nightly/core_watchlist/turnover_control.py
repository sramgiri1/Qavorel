"""Turnover controls for the Core 50 watchlist."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import resolve_path
from .core_watchlist_types import CoreWatchlistRecord, TurnoverDecision


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def apply_turnover_control(records: list[CoreWatchlistRecord], selected_tickers: list[str], config: dict[str, Any]) -> tuple[list[str], dict[str, Any]]:
    settings = config.get("turnover_control", {}) if isinstance(config.get("turnover_control"), dict) else {}
    if not settings.get("enabled", True):
        return selected_tickers, {"decisions": [], "additions": [], "removals": [], "review_for_removal": []}
    previous = _previous_records(config)
    previous_selected = {ticker for ticker, row in previous.items() if row.get("selected", True)}
    selected = list(dict.fromkeys(selected_tickers))
    max_add = int(settings.get("max_additions_per_rebuild", 10))
    max_remove = int(settings.get("max_removals_per_rebuild", 10))
    additions = [ticker for ticker in selected if ticker not in previous_selected]
    removals = [ticker for ticker in previous_selected if ticker not in set(selected)]
    if previous_selected and len(additions) > max_add:
        for ticker in additions[max_add:]:
            selected.remove(ticker)
        additions = additions[:max_add]
    if previous_selected and len(removals) > max_remove:
        retained = removals[max_remove:]
        selected.extend(ticker for ticker in retained if ticker not in selected)
        removals = removals[:max_remove]
    selected_set = set(selected)
    decisions: list[TurnoverDecision] = []
    now = utc_now()
    by_ticker = {row.ticker: row for row in records}
    for row in records:
        if row.ticker in selected_set:
            row.selected = True
            row.retained_from_previous = row.ticker in previous_selected
            row.turnover_status = "retained" if row.retained_from_previous else "added"
            row.added_at = previous.get(row.ticker, {}).get("added_at") or now
            row.selection_reason = "Retained from previous Core 50." if row.retained_from_previous else "Selected by score, sector balance, and liquidity."
        else:
            row.selected = False
            row.turnover_status = "review_for_removal" if row.ticker in previous_selected and settings.get("manual_review_before_removal", True) else "candidate_not_selected"
            row.selection_reason = "Not selected after score and sector balance."
        decisions.append(TurnoverDecision(row.ticker, row.turnover_status, row.selection_reason, row.retained_from_previous))
    return selected, {"decisions": [item.to_dict() for item in decisions], "additions": additions, "removals": removals, "review_for_removal": [ticker for ticker in removals if by_ticker.get(ticker)]}


def write_turnover_outputs(turnover: dict[str, Any], config: dict[str, Any]) -> dict[str, str]:
    base = resolve_path("projects/alphahunter/output/nightly/core_watchlist/core_watchlist_turnover.json")
    md = base.with_suffix(".md")
    base.parent.mkdir(parents=True, exist_ok=True)
    base.write_text(json.dumps(turnover, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    md.write_text(_render_turnover(turnover), encoding="utf-8")
    return {"core_watchlist_turnover_json": str(base), "core_watchlist_turnover_md": str(md)}


def _previous_records(config: dict[str, Any]) -> dict[str, dict[str, Any]]:
    path = resolve_path(config.get("input_files", {}).get("previous_core_watchlist_json", "projects/alphahunter/output/nightly/core_watchlist/latest_core_watchlist.json"))
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    rows = payload.get("records", payload if isinstance(payload, list) else [])
    return {str(row.get("ticker", "")).upper(): row for row in rows if isinstance(row, dict)}


def _render_turnover(turnover: dict[str, Any]) -> str:
    return "\n".join(
        [
            "# Core Watchlist Turnover",
            "",
            f"- Additions: {len(turnover.get('additions', []))}",
            f"- Removals: {len(turnover.get('removals', []))}",
            f"- Review for removal: {len(turnover.get('review_for_removal', []))}",
            "",
        ]
    )
