"""Repeat-pick history and selection score adjustments."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .pool_ordering import LIVE_SOURCE_TYPES


HISTORY_PATH = Path("projects/alphahunter/output/nightly/selection_history/selection_history.jsonl")


def load_history(path: Path = HISTORY_PATH) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        try:
            row = json.loads(line)
        except Exception:
            continue
        if isinstance(row, dict):
            rows.append(row)
    return rows


def apply_repeat_control(
    pool: list[dict[str, Any]],
    *,
    section: str,
    selection_mode: str,
    config: dict[str, Any],
    history: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    rotation = config.get("selection_rotation") if isinstance(config.get("selection_rotation"), dict) else {}
    enabled = bool(rotation.get("enabled", config.get("_selection_rotation_enabled", True)))
    penalty = float(config.get("_repeat_penalty") or rotation.get("repeat_penalty") or 15)
    cooldown = int(config.get("_repeat_cooldown_days") or rotation.get("repeat_cooldown_days") or 2)
    allow_repeats = bool(config.get("_allow_repeat_picks") or rotation.get("allow_repeat_if_user_allows_repeats", True))
    no_repeats = bool(config.get("_no_repeat_picks"))
    history_rows = history if history is not None else load_history()
    output: list[dict[str, Any]] = []
    for item in pool:
        row = dict(item)
        ticker = str(row.get("ticker") or "").upper()
        stats = _repeat_stats(ticker, section, history_rows)
        base_score = _base_score(row)
        fresh_reason = _fresh_repeat_reason(row)
        is_repeat = stats["repeat_count_7d"] > 0
        repeat_penalty = penalty if enabled and is_repeat and selection_mode == "live-first" else 0.0
        if is_repeat and fresh_reason:
            repeat_penalty = min(repeat_penalty, penalty / 2)
        if no_repeats and is_repeat and not fresh_reason:
            row["selection_blocked_by_repeat_control"] = True
            row.setdefault("selection_warnings", []).append(f"Repeat suppressed by --no-repeat-picks for {cooldown} day cooldown.")
            repeat_penalty = max(repeat_penalty, 1000.0)
        if is_repeat and not allow_repeats and not fresh_reason:
            row["selection_blocked_by_repeat_control"] = True
            repeat_penalty = max(repeat_penalty, 1000.0)
        row["base_selection_score"] = base_score
        row["repeat_penalty_applied"] = repeat_penalty
        row["final_selection_score"] = round(base_score - repeat_penalty - _fallback_penalty(row, selection_mode), 4)
        row["is_repeat_pick"] = is_repeat
        row["repeat_count_2d"] = stats["repeat_count_2d"]
        row["repeat_count_7d"] = stats["repeat_count_7d"]
        row["last_selected_at"] = stats["last_selected_at"]
        row["last_selected_section"] = stats["last_selected_section"]
        row["repeat_reason"] = "previously selected within 7 days" if is_repeat else ""
        row["repeat_allowed_reason"] = fresh_reason if is_repeat else ""
        output.append(row)
    output.sort(key=lambda row: (bool(row.get("selection_blocked_by_repeat_control")), int(row.get("selection_sort_priority") or 0), -float(row.get("final_selection_score") or 0), int(row.get("rank") or row.get("rank_before_sector_balance") or 9999)))
    return output


def _repeat_stats(ticker: str, section: str, history: list[dict[str, Any]]) -> dict[str, Any]:
    if not ticker:
        return {"repeat_count_2d": 0, "repeat_count_7d": 0, "last_selected_at": "", "last_selected_section": ""}
    now = datetime.now(timezone.utc)
    repeat_2d = 0
    repeat_7d = 0
    last_at = ""
    last_section = ""
    for row in history:
        if str(row.get("ticker") or "").upper() != ticker:
            continue
        selected_at = _parse_time(row.get("selected_at"))
        if selected_at is None:
            continue
        age_days = (now - selected_at).total_seconds() / 86400
        if age_days <= 2:
            repeat_2d += 1
        if age_days <= 7:
            repeat_7d += 1
        if not last_at or str(row.get("selected_at") or "") > last_at:
            last_at = str(row.get("selected_at") or "")
            last_section = str(row.get("section") or section)
    return {"repeat_count_2d": repeat_2d, "repeat_count_7d": repeat_7d, "last_selected_at": last_at, "last_selected_section": last_section}


def _fresh_repeat_reason(row: dict[str, Any]) -> str:
    source_type = str(row.get("selected_source_type") or "")
    if source_type in LIVE_SOURCE_TYPES:
        return "fresh live mover" if "gainer" in source_type else "fresh live source"
    if row.get("fresh_news_used"):
        return "fresh catalyst/news check"
    if row.get("plan_repaired_today"):
        return "plan repaired today"
    status = str(row.get("ready_to_enter_status") or row.get("plan_status") or row.get("actionability_status") or "").lower()
    if "entry" in status and ("active" in status or "ready" in status):
        return "still in active entry zone"
    return ""


def _fallback_penalty(row: dict[str, Any], selection_mode: str) -> float:
    if selection_mode != "live-first":
        return 0.0
    source_type = str(row.get("selected_source_type") or "")
    if source_type == "current_email_section":
        return 25.0
    if row.get("selected_from_latest_artifact"):
        return 10.0
    if str(row.get("quote_freshness_status") or row.get("price_freshness") or "").lower() == "stale":
        return 50.0
    return 0.0


def _base_score(row: dict[str, Any]) -> float:
    for key in ("final_selection_score", "final_setup_score", "actionability_score", "setup_quality_score", "mover_score", "base_quality_score"):
        value = _number(row.get(key))
        if value is not None:
            return float(value)
    rank = _number(row.get("rank") or row.get("rank_before_sector_balance"))
    if rank is not None:
        return max(0.0, 100.0 - float(rank))
    return 0.0


def _parse_time(value: Any) -> datetime | None:
    if not value:
        return None
    text = str(value).replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _number(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value).replace(",", "").strip())
    except ValueError:
        return None
