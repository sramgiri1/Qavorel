"""Local actionability gate for setup-like Qavorel candidates."""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import PRODUCT_BRAND, brand_metadata
from projects.alphahunter.branding.brand_assets import data_uri_img_tag, favicon_data_uri
from projects.alphahunter.nightly.config import resolve_path


DEFAULT_OUTPUT_DIR = Path("projects/alphahunter/output/nightly/ready_to_enter")
DEFAULT_ACTIONABILITY_OUTPUT_DIR = Path("projects/alphahunter/output/nightly/actionability")
READY_STATUSES = {
    "Ready Now",
    "Breakout Trigger Active",
    "Retest Entry Active",
    "Support Entry Active",
}
DISPLAY_HARD_BLOCKERS = {
    "Not Ready - Research Plan Pending",
    "Not Ready - Invalid Plan",
    "Not Ready - Stale Data",
    "target_too_stretched",
    "impossible_reward_risk",
    "base_score_too_low",
}
ACTIONABILITY_HARD_BLOCKERS = {
    *DISPLAY_HARD_BLOCKERS,
    "missing_next_action_condition",
    "weak_or_impossible_reward_risk",
}


def apply_ready_gate(
    rows: list[dict[str, Any]],
    *,
    section: str,
    target_count: int = 5,
    minimum_current_price_rr: float = 1.5,
    max_watchlist_rows: int = 5,
) -> dict[str, Any]:
    """Evaluate rows and return actionable display selections plus diagnostics.

    Immediate readiness is a sorting and badge input. Pullback and trigger-watch
    candidates remain actionable when the saved plan is complete, geometry is
    valid, and the next condition is explicit.
    """

    evaluated: list[dict[str, Any]] = []
    ready: list[dict[str, Any]] = []
    not_ready: list[dict[str, Any]] = []
    display_pool: list[dict[str, Any]] = []
    hard_excluded: list[dict[str, Any]] = []
    diagnostics: list[dict[str, Any]] = []
    evaluator = evaluate_emerging_ready if section == "emerging_ready_entry" else evaluate_sp500_ready

    for index, row in enumerate(rows, start=1):
        if not isinstance(row, dict):
            continue
        item = dict(row)
        result = evaluator(item, minimum_current_price_rr=minimum_current_price_rr)
        item.update(result)
        item["rank_before_ready_gate"] = item.get("rank") or index
        item["readiness_sort_rank"] = _readiness_sort_rank(item, section=section)
        evaluated.append(item)
        if result.get("actionable_for_email"):
            display_pool.append(item)
        else:
            hard_excluded.append(item)
        if result["ready_to_enter"]:
            ready.append(item)
        else:
            not_ready.append(item)
        if not result.get("actionable_for_email"):
            diagnostics.append(_diagnostic(item, section=section, rank_before_gate=index))

    display_pool.sort(key=lambda item: (int(item.get("readiness_sort_rank") or 99), int(item.get("rank_before_ready_gate") or 9999)))
    selected = display_pool[:target_count]
    selected_ids = {id(item) for item in selected}
    ready_selected = [item for item in selected if item.get("ready_to_enter")]
    not_ready_selected = [item for item in selected if not item.get("ready_to_enter")]
    additional_watchlist = [item for item in display_pool if id(item) not in selected_ids and not item.get("ready_to_enter")]
    for rank, item in enumerate(selected, start=1):
        item["display_rank"] = rank
    for rank, item in enumerate(ready_selected, start=1):
        item["ready_rank"] = rank
    reasons = Counter()
    for item in diagnostics:
        blockers = item.get("blockers") if isinstance(item.get("blockers"), list) else []
        reasons[str(blockers[0] if blockers else item.get("ready_to_enter_status") or "not_ready")] += 1
    return {
        "display_items": selected,
        "actionable_items": selected,
        "ready_items": ready_selected,
        "display_not_ready_items": not_ready_selected,
        "not_ready_items": additional_watchlist[:max_watchlist_rows],
        "all_not_ready_items": not_ready,
        "hard_excluded_items": hard_excluded,
        "evaluated_items": evaluated,
        "diagnostics": diagnostics,
        "summary": {
            "ready_to_enter_enabled": True,
            "actionable_for_email_enabled": True,
            "ready_target_count": target_count,
            "actionable_target_count": target_count,
            "display_target_count": target_count,
            "display_count": len(selected),
            "actionable_count": len(selected),
            "display_candidate_count": len(display_pool),
            "actionable_candidate_count": len(display_pool),
            "ready_count": len(ready_selected),
            "ready_candidate_count": len(ready),
            "display_not_ready_count": len(not_ready_selected),
            "not_ready_count": len(not_ready),
            "hard_excluded_count": len(hard_excluded),
            "candidates_evaluated_for_readiness": len(evaluated),
            "display_selected_tickers": [item.get("ticker") for item in selected],
            "actionable_selected_tickers": [item.get("ticker") for item in selected],
            "ready_selected_tickers": [item.get("ticker") for item in ready_selected],
            "display_not_ready_tickers": [item.get("ticker") for item in not_ready_selected],
            "not_ready_tickers": [item.get("ticker") for item in additional_watchlist[:max_watchlist_rows]],
            "ready_gate_top_reasons": dict(reasons.most_common(5)),
        },
    }


def evaluate_sp500_ready(item: dict[str, Any], *, minimum_current_price_rr: float = 1.5) -> dict[str, Any]:
    blockers: list[str] = []
    current = _number(item.get("current_price"))
    entry_low, entry_high = _entry_zone(item)
    trigger = _number(item.get("trigger_price"))
    target_2 = _number(item.get("target_2"))
    invalidation = _number(item.get("invalidation"))
    current_rr = _current_rr(item, current=current, target=target_2, invalidation=invalidation)
    planned_rr = _planned_rr(item)
    plan_status = str(item.get("plan_status") or "")
    setup_type = str(item.get("setup_type") or "")
    lower_status = plan_status.lower()
    lower_setup = setup_type.lower()

    if not item.get("complete_research_setup"):
        blockers.append("Not Ready - Research Plan Pending")
    if str(item.get("signal") or "").upper() in {"DATA_BLOCKED", "AVOID"}:
        blockers.append("Not Ready - Invalid Plan")
    if "invalid" in str(item.get("plan_geometry_status") or "").lower():
        blockers.append("Not Ready - Invalid Plan")
    if _freshness_is_stale(item):
        blockers.append("Not Ready - Stale Data")
    atr_blocker = _atr_blocker(item.get("atr_check"))
    if atr_blocker:
        blockers.append(atr_blocker)
    if not _volume_ok(item.get("volume_confirmation")):
        blockers.append("volume_confirmation_not_positive")
    if current is None or target_2 is None or invalidation is None or entry_low is None or entry_high is None:
        blockers.append("Not Ready - Research Plan Pending")
    if current_rr is None and planned_rr is None:
        blockers.append("impossible_reward_risk")
    elif current_rr is not None and current_rr < minimum_current_price_rr:
        blockers.append("Not Ready - Weak Current R/R")
    if "deep pullback" in lower_status or "deep pullback" in lower_setup:
        blockers.append("Not Ready - Wait for Deep Pullback")
    elif "wait for pullback" in lower_status or "pullback" in lower_status and "entry active" not in lower_status:
        blockers.append("Not Ready - Wait for Pullback")
    if "pending" in lower_status and "entry zone active" not in lower_status:
        blockers.append("Not Ready - Breakout Trigger Pending")

    ready_status = ""
    if current is not None and entry_low is not None and entry_high is not None and entry_low <= current <= entry_high:
        ready_status = "Ready Now" if "entry zone active" in lower_status else "Support Entry Active"
    elif "breakout" in lower_setup and trigger is not None and current is not None:
        atr = _number(item.get("atr")) or _atr_from_plan(item)
        max_extension = (0.5 * atr) if atr else max(trigger * 0.01, 0.01)
        if current >= trigger and current <= trigger + max_extension:
            ready_status = "Breakout Trigger Active"
        else:
            blockers.append("Not Ready - Breakout Trigger Pending")
    elif "retest" in lower_setup and current is not None and entry_low is not None and entry_high is not None and entry_low <= current <= entry_high:
        ready_status = "Retest Entry Active"

    if not ready_status:
        ready_status = _preferred_status(blockers, default="Watch-First", section="sp500_ready_setup")
    ready = ready_status in READY_STATUSES and not _ready_blockers(blockers)
    if not ready and ready_status in READY_STATUSES:
        ready_status = _preferred_status(blockers, default="Watch-First", section="sp500_ready_setup")
    if ready and current_rr is not None and current_rr < minimum_current_price_rr:
        ready = False
        ready_status = "Not Ready - Weak Current R/R"
        blockers.append(ready_status)
    reason = _ready_reason(item, ready_status, current_rr=current_rr)
    next_condition = _needed_condition(item, entry_low=entry_low, entry_high=entry_high, trigger=trigger)
    return _result(ready, ready_status, blockers, reason, current_rr=current_rr, planned_rr=planned_rr, next_condition=next_condition)


def evaluate_emerging_ready(item: dict[str, Any], *, minimum_current_price_rr: float = 1.5) -> dict[str, Any]:
    blockers: list[str] = []
    current = _number(item.get("current_price"))
    entry_low, entry_high = _entry_zone(item)
    trigger = _number(item.get("trigger_price"))
    breakout = _number(item.get("breakout_level"))
    target_2 = _number(item.get("target_2"))
    invalidation = _number(item.get("invalidation_level") or item.get("invalidation"))
    current_rr = _current_rr(item, current=current, target=target_2, invalidation=invalidation)
    planned_rr = _planned_rr(item)
    setup_type = str(item.get("setup_type") or "")
    stage = str(item.get("pre_breakout_stage") or "")
    activation = str(item.get("activation_trigger") or "")
    base_score = _number(item.get("base_quality_score"))

    if item.get("completion_status") != "complete":
        blockers.append("Not Ready - Research Plan Pending")
    if current is None or entry_low is None or entry_high is None or target_2 is None or invalidation is None:
        blockers.append("Not Ready - Research Plan Pending")
    if trigger is None and breakout is None:
        blockers.append("Not Ready - Breakout Trigger Pending")
    if _freshness_is_stale(item):
        blockers.append("Not Ready - Stale Data")
    atr_blocker = _atr_blocker(item.get("atr_check"))
    if atr_blocker == "target_too_stretched" or str(item.get("target_2_status") or "").lower() == "too_stretched":
        blockers.append("target_too_stretched")
    elif atr_blocker:
        blockers.append(atr_blocker)
    if base_score is not None and base_score < 40 and not item.get("early_stage_warning"):
        blockers.append("base_score_too_low")
    if current_rr is None and planned_rr is None:
        blockers.append("impossible_reward_risk")
    elif current_rr is not None and current_rr < minimum_current_price_rr:
        blockers.append("Not Ready - Weak Current R/R")

    ready_status = ""
    trigger_level = trigger if trigger is not None else breakout
    atr = _number(item.get("atr")) or _atr_from_plan(item)
    max_extension = (0.5 * atr) if atr else (trigger_level * 0.01 if trigger_level else 0)
    lower_stage = f"{setup_type} {stage} {activation}".lower()
    if trigger_level is not None and current is not None and current >= trigger_level and current <= trigger_level + max_extension:
        if _volume_ok(item.get("volume_confirmation") or item.get("accumulation_label")):
            ready_status = "Breakout Trigger Active"
        else:
            blockers.append("volume_confirmation_not_positive")
    elif "retest" in lower_stage and current is not None and entry_low is not None and entry_high is not None and entry_low <= current <= entry_high:
        ready_status = "Retest Entry Active"
    elif current is not None and entry_low is not None and entry_high is not None and entry_low <= current <= entry_high and breakout is not None and current < breakout:
        ready_status = "Support Entry Active"
    else:
        blockers.append("Not Ready - Breakout Trigger Pending")
        ready_status = "Not Ready - Breakout Trigger Pending"

    if not ready_status:
        ready_status = _preferred_status(blockers, default="Watch-First", section="emerging_ready_entry")
    ready = ready_status in READY_STATUSES and not _ready_blockers(blockers)
    if not ready and ready_status in READY_STATUSES:
        ready_status = _preferred_status(blockers, default="Watch-First", section="emerging_ready_entry")
    if ready and current_rr is not None and current_rr < minimum_current_price_rr:
        ready = False
        ready_status = "Not Ready - Weak Current R/R"
        blockers.append(ready_status)
    reason = _ready_reason(item, ready_status, current_rr=current_rr)
    next_condition = _needed_condition(item, entry_low=entry_low, entry_high=entry_high, trigger=trigger_level)
    return _result(ready, ready_status, blockers, reason, current_rr=current_rr, planned_rr=planned_rr, next_condition=next_condition)


def write_ready_gate_diagnostics(
    *,
    sections: dict[str, dict[str, Any]],
    output_dir: str | Path = DEFAULT_OUTPUT_DIR,
) -> dict[str, str]:
    out = resolve_path(str(output_dir))
    out.mkdir(parents=True, exist_ok=True)
    diagnostics = []
    summaries: dict[str, Any] = {}
    for section, payload in sections.items():
        diagnostics.extend(payload.get("diagnostics", []))
        summaries[section] = payload.get("summary", {})
    reasons = Counter()
    for item in diagnostics:
        blockers = item.get("blockers") if isinstance(item.get("blockers"), list) else []
        reasons[str(blockers[0] if blockers else item.get("ready_to_enter_status") or "not_ready")] += 1
    payload = {
        **brand_metadata(),
        "generated_at": _utc_now(),
        "mode": "ready_to_enter_gate_diagnostics",
        "diagnostic_count": len(diagnostics),
        "summaries": summaries,
        "top_rejection_reasons": dict(reasons.most_common(8)),
        "diagnostics": diagnostics,
        "provider_calls_made": 0,
        "fmp_calls_made": 0,
    }
    json_path = out / "latest_ready_gate_diagnostics.json"
    html_path = out / "latest_ready_gate_diagnostics.html"
    json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    html_path.write_text(_render_diagnostics_html(payload), encoding="utf-8")
    return {"json": str(json_path), "html": str(html_path)}


def write_actionability_diagnostics(
    *,
    sections: dict[str, dict[str, Any]],
    output_dir: str | Path = DEFAULT_ACTIONABILITY_OUTPUT_DIR,
) -> dict[str, str]:
    out = resolve_path(str(output_dir))
    out.mkdir(parents=True, exist_ok=True)
    diagnostics = []
    summaries: dict[str, Any] = {}
    for section, payload in sections.items():
        diagnostics.extend(payload.get("diagnostics", []))
        summaries[section] = payload.get("summary", {})
    reasons = Counter()
    for item in diagnostics:
        blockers = item.get("actionability_blockers") if isinstance(item.get("actionability_blockers"), list) else item.get("blockers", [])
        reasons[str(blockers[0] if blockers else item.get("actionability_status") or "not_actionable")] += 1
    payload = {
        **brand_metadata(),
        "generated_at": _utc_now(),
        "mode": "actionability_diagnostics",
        "diagnostic_count": len(diagnostics),
        "summaries": summaries,
        "top_rejection_reasons": dict(reasons.most_common(8)),
        "diagnostics": diagnostics,
        "provider_calls_made": 0,
        "fmp_calls_made": 0,
    }
    json_path = out / "latest_actionability_diagnostics.json"
    html_path = out / "latest_actionability_diagnostics.html"
    json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    html_path.write_text(_render_diagnostics_html(payload, title="Actionability Diagnostics"), encoding="utf-8")
    return {"json": str(json_path), "html": str(html_path)}


def write_ready_count_status(
    *,
    sections: dict[str, dict[str, Any]],
    output_dir: str | Path = DEFAULT_OUTPUT_DIR,
) -> dict[str, str]:
    out = resolve_path(str(output_dir))
    out.mkdir(parents=True, exist_ok=True)
    errors = []
    section_rows = []
    for section_name, payload in sections.items():
        requested = int(payload.get("requested_count") or 0)
        found = int(payload.get("found_count") or 0)
        required = bool(payload.get("required", True))
        passed = (found >= requested) if required else True
        if not passed:
            errors.append(f"{section_name}: found {found}, requested {requested}")
        section_rows.append({**payload, "section": section_name, "passed": passed})
    data = {
        **brand_metadata(),
        "generated_at": _utc_now(),
        "mode": "investment_ready_count_status",
        "status": "passed" if not errors else "blocked",
        "strict_requested_count": True,
        "sections": section_rows,
        "errors": errors,
    }
    json_path = out / "latest_ready_count_status.json"
    html_path = out / "latest_ready_count_status.html"
    json_path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    html_path.write_text(_render_count_status_html(data), encoding="utf-8")
    return {"json": str(json_path), "html": str(html_path)}


def write_actionability_count_status(
    *,
    sections: dict[str, dict[str, Any]],
    output_dir: str | Path = DEFAULT_ACTIONABILITY_OUTPUT_DIR,
) -> dict[str, str]:
    out = resolve_path(str(output_dir))
    out.mkdir(parents=True, exist_ok=True)
    errors = []
    section_rows = []
    for section_name, payload in sections.items():
        requested = int(payload.get("requested_count") or 0)
        found = int(payload.get("found_count") or 0)
        required = bool(payload.get("required", True))
        passed = (found >= requested) if required else True
        if not passed:
            errors.append(f"{section_name}: found {found}, requested {requested}")
        section_rows.append({**payload, "section": section_name, "passed": passed})
    data = {
        **brand_metadata(),
        "generated_at": _utc_now(),
        "mode": "actionability_count_status",
        "status": "passed" if not errors else "blocked",
        "strict_requested_count": True,
        "sections": section_rows,
        "errors": errors,
    }
    json_path = out / "latest_actionability_count_status.json"
    html_path = out / "latest_actionability_count_status.html"
    json_path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    html_path.write_text(_render_count_status_html(data, title="Actionability Count Status"), encoding="utf-8")
    return {"json": str(json_path), "html": str(html_path)}


def _result(
    ready: bool,
    status: str,
    blockers: list[str],
    reason: str,
    *,
    current_rr: float | None,
    planned_rr: float | None,
    next_condition: str,
) -> dict[str, Any]:
    clean_blockers = []
    for blocker in blockers:
        if blocker not in clean_blockers and blocker not in READY_STATUSES:
            clean_blockers.append(blocker)
    actionability_blockers = _actionability_blockers(clean_blockers, current_rr=current_rr, planned_rr=planned_rr, next_condition=next_condition)
    display_eligible = not _display_hard_blockers(clean_blockers)
    actionable = not actionability_blockers
    score = 100 if ready else max(0, 82 - 8 * len([blocker for blocker in clean_blockers if blocker not in DISPLAY_HARD_BLOCKERS]))
    actionability_status = _actionability_status(status)
    actionability_reason = _actionability_reason(actionability_status, next_condition, current_rr=current_rr, planned_rr=planned_rr)
    return {
        "ready_to_enter": bool(ready),
        "ready_to_enter_status": status,
        "readiness_badge": _readiness_badge(status),
        "ready_to_enter_reason": reason,
        "ready_to_enter_blockers": clean_blockers,
        "investment_ready": bool(ready),
        "investment_ready_status": _investment_status(status) if ready else _blocked_investment_status(status, clean_blockers),
        "investment_ready_reason": reason,
        "investment_ready_blockers": clean_blockers,
        "investment_ready_score": score,
        "investment_ready_source": "ready_to_enter_gate",
        "actionable_for_email": bool(actionable),
        "actionability_status": actionability_status if actionable else _blocked_actionability_status(status, actionability_blockers),
        "actionability_reason": actionability_reason if actionable else "Candidate is excluded from the normal email by the actionability gate.",
        "actionability_blockers": actionability_blockers,
        "actionability_score": score,
        "actionability_source": "actionability_gate",
        "next_action_condition": next_condition,
        "display_eligible": display_eligible,
        "display_exclusion_reason": _display_exclusion_reason(clean_blockers) if not display_eligible else "",
        "entry_readiness_score": score,
        "entry_readiness_label": "Ready" if ready else "Not Ready",
        "current_price_rr_to_target_2": round(current_rr, 2) if current_rr is not None else None,
    }


def _diagnostic(item: dict[str, Any], *, section: str, rank_before_gate: int) -> dict[str, Any]:
    entry_low, entry_high = _entry_zone(item)
    trigger = _number(item.get("trigger_price") or item.get("breakout_level"))
    return {
        "ticker": item.get("ticker"),
        "company_name": item.get("company_name"),
        "section": section,
        "rank_before_gate": item.get("rank") or rank_before_gate,
        "ready_to_enter": False,
        "ready_to_enter_status": item.get("ready_to_enter_status"),
        "actionable_for_email": False,
        "actionability_status": item.get("actionability_status"),
        "actionability_blockers": item.get("actionability_blockers", []),
        "blockers": item.get("ready_to_enter_blockers", []),
        "needed_condition": _needed_condition(item, entry_low=entry_low, entry_high=entry_high, trigger=trigger),
        "next_action_condition": item.get("next_action_condition") or _needed_condition(item, entry_low=entry_low, entry_high=entry_high, trigger=trigger),
        "current_price": item.get("current_price"),
        "entry_zone": _entry_zone_text(item, entry_low, entry_high),
        "trigger_price": trigger,
        "current_rr": item.get("current_price_rr_to_target_2"),
        "plan_status": item.get("plan_status") or item.get("pre_breakout_stage"),
        "recommended_wait_condition": _needed_condition(item, entry_low=entry_low, entry_high=entry_high, trigger=trigger),
    }


def _ready_blockers(blockers: list[str]) -> bool:
    hard = {
        "Not Ready - Research Plan Pending",
        "Not Ready - Invalid Plan",
        "Not Ready - Stale Data",
        "Not Ready - Wait for Pullback",
        "Not Ready - Wait for Deep Pullback",
        "Not Ready - Breakout Trigger Pending",
        "Not Ready - Weak Current R/R",
        "target_too_stretched",
        "base_score_too_low",
        "volume_confirmation_not_positive",
    }
    return any(blocker in hard for blocker in blockers)


def _display_hard_blockers(blockers: list[str]) -> bool:
    return any(blocker in DISPLAY_HARD_BLOCKERS for blocker in blockers)


def _display_exclusion_reason(blockers: list[str]) -> str:
    for blocker in blockers:
        if blocker in DISPLAY_HARD_BLOCKERS:
            return blocker
    return ""


def _actionability_blockers(
    blockers: list[str],
    *,
    current_rr: float | None,
    planned_rr: float | None,
    next_condition: str,
) -> list[str]:
    action_blockers = [blocker for blocker in blockers if blocker in ACTIONABILITY_HARD_BLOCKERS]
    if "Not Ready - Weak Current R/R" in blockers and (planned_rr is None or planned_rr < 1.5):
        action_blockers.append("weak_or_impossible_reward_risk")
    if not str(next_condition or "").strip() or str(next_condition).lower().strip() in {"n/a", "unknown"}:
        action_blockers.append("missing_next_action_condition")
    clean: list[str] = []
    for blocker in action_blockers:
        if blocker not in clean:
            clean.append(blocker)
    return clean


def _actionability_status(status: str) -> str:
    clean = _readiness_badge(status)
    mapping = {
        "Breakout Trigger Active": "Ready Now",
        "Retest Entry Active": "Ready Now",
        "Support Entry Active": "Entry Zone Active",
        "Research Plan Pending": "Missing Plan Levels",
        "Weak Current R/R": "Weak / Impossible R/R",
    }
    if clean in mapping:
        return mapping[clean]
    allowed = {
        "Ready Now",
        "Entry Zone Active",
        "Wait for Pullback",
        "Wait for Deep Pullback",
        "Breakout Trigger Pending",
        "Retest Pending",
        "Watch-First",
        "Near Breakout",
        "Base Forming",
        "Early Accumulation",
    }
    return clean if clean in allowed else "Watch-First"


def _blocked_actionability_status(status: str, blockers: list[str]) -> str:
    text = " ".join([status, *blockers]).lower()
    if "research plan pending" in text:
        return "Missing Plan Levels"
    if "invalid" in text:
        return "Invalid Plan"
    if "stale" in text:
        return "Stale Critical Data"
    if "target_too_stretched" in text or "too stretched" in text:
        return "Target Too Stretched"
    if "impossible" in text or "weak" in text:
        return "Weak / Impossible R/R"
    if "next_action" in text or "next action" in text:
        return "No Clear Entry Condition"
    return "Invalid Plan"


def _actionability_reason(status: str, next_condition: str, *, current_rr: float | None, planned_rr: float | None) -> str:
    rr = current_rr if current_rr is not None else planned_rr
    rr_text = f"{rr:.2f}R" if rr is not None else "documented reward/risk"
    return f"{status} with complete saved plan levels, {rr_text}, and next condition: {next_condition}"


def _preferred_status(blockers: list[str], *, default: str, section: str) -> str:
    if section == "emerging_ready_entry":
        order = [
            "Not Ready - Breakout Trigger Pending",
            "Not Ready - Weak Current R/R",
            "base_score_too_low",
            "volume_confirmation_not_positive",
            "atr_check_not_ready",
            "Not Ready - Research Plan Pending",
            "Not Ready - Invalid Plan",
            "Not Ready - Stale Data",
        ]
    else:
        order = [
            "Not Ready - Wait for Deep Pullback",
            "Not Ready - Wait for Pullback",
            "Not Ready - Breakout Trigger Pending",
            "Not Ready - Weak Current R/R",
            "volume_confirmation_not_positive",
            "atr_check_not_ready",
            "Not Ready - Research Plan Pending",
            "Not Ready - Invalid Plan",
            "Not Ready - Stale Data",
        ]
    for preferred in order:
        if preferred in blockers:
            return _status_from_blocker(preferred)
    for blocker in blockers:
        if blocker.startswith("Not Ready -"):
            return blocker
    return default


def _status_from_blocker(blocker: str) -> str:
    mapping = {
        "volume_confirmation_not_positive": "Watch-First",
        "atr_check_not_ready": "Watch-First",
        "base_score_too_low": "Watch-First",
    }
    return mapping.get(blocker, blocker)


def _readiness_badge(status: str) -> str:
    if status.startswith("Not Ready - "):
        return status.replace("Not Ready - ", "", 1)
    return status or "Watch-First"


def _investment_status(status: str) -> str:
    return {
        "Ready Now": "Entry Ready",
        "Breakout Trigger Active": "Breakout Active",
        "Retest Entry Active": "Retest Active",
        "Support Entry Active": "Support Entry Active",
    }.get(status, "Entry Ready")


def _blocked_investment_status(status: str, blockers: list[str]) -> str:
    text = " ".join([status, *blockers]).lower()
    if "data_blocked" in text or "data blocked" in text:
        return "Data Blocked"
    if "avoid" in text:
        return "Avoid"
    if "invalid" in text:
        return "Invalid Plan"
    if "stale" in text:
        return "Stale Data"
    if "target_too_stretched" in text or "too stretched" in text:
        return "Target Too Stretched"
    if "research plan pending" in text:
        return "Research Plan Pending"
    if "deep pullback" in text:
        return "Wait for Deep Pullback"
    if "pullback" in text:
        return "Wait for Pullback"
    if "trigger pending" in text:
        return "Breakout Trigger Pending"
    if "weak current r/r" in text:
        return "Weak Current R/R"
    return "Not Ready"


def _readiness_sort_rank(item: dict[str, Any], *, section: str) -> int:
    status = str(item.get("ready_to_enter_status") or "")
    badge = str(item.get("readiness_badge") or _readiness_badge(status))
    combined = " ".join(
        str(item.get(key) or "")
        for key in ("setup_type", "plan_status", "pre_breakout_stage", "activation_trigger", "readiness_badge")
    ).lower()
    if section == "emerging_ready_entry":
        if status == "Breakout Trigger Active":
            return 1
        if status == "Retest Entry Active":
            return 2
        if status == "Support Entry Active":
            return 3
        if "trigger pending" in badge.lower() or "breakout trigger pending" in status.lower():
            return 4
        if "accumulation" in combined:
            return 5
        if "base" in combined:
            return 6
        return 7
    if status == "Ready Now":
        return 1
    if status == "Breakout Trigger Active":
        return 2
    if status == "Retest Entry Active":
        return 3
    if status == "Support Entry Active":
        return 4
    if "wait for pullback" in status.lower():
        return 5
    if "wait for deep pullback" in status.lower():
        return 6
    if "trigger pending" in status.lower():
        return 7
    return 8


def _ready_reason(item: dict[str, Any], status: str, *, current_rr: float | None) -> str:
    ticker = item.get("ticker") or "Candidate"
    if status in READY_STATUSES:
        rr = f"{current_rr:.2f}R" if current_rr is not None else "acceptable R/R"
        return f"{ticker} passed the ready-to-enter gate with {status.lower()} and current-price R/R of {rr}."
    return f"{ticker} is not in the active entry/trigger window for the main email."


def _needed_condition(item: dict[str, Any], *, entry_low: float | None, entry_high: float | None, trigger: float | None) -> str:
    status = str(item.get("ready_to_enter_status") or "")
    if item.get("next_action_condition"):
        return str(item.get("next_action_condition"))
    if "Pullback" in status and entry_low is not None and entry_high is not None:
        return f"Watch for price to enter ${entry_low:.2f} - ${entry_high:.2f}."
    if "Breakout Trigger Pending" in status and trigger is not None:
        return f"Watch for close above ${trigger:.2f} on constructive volume."
    if "Weak Current R/R" in status:
        return "current-price reward/risk must improve to at least the configured threshold"
    if "Research Plan Pending" in status:
        return "complete plan levels must be available"
    if entry_low is not None and entry_high is not None:
        return f"Review while price is near ${entry_low:.2f} - ${entry_high:.2f} or the listed trigger activates."
    return "Use the listed activation trigger from the saved plan before treating the setup as active."


def _entry_zone(item: dict[str, Any]) -> tuple[float | None, float | None]:
    low = _number(item.get("ideal_entry_low"))
    high = _number(item.get("ideal_entry_high"))
    if low is not None and high is not None:
        return min(low, high), max(low, high)
    text = str(item.get("entry_zone") or "")
    values = [_number(value) for value in re.findall(r"\$?\s*([0-9][0-9,]*(?:\.[0-9]+)?)", text)]
    values = [value for value in values if value is not None]
    if len(values) >= 2:
        return min(values[0], values[1]), max(values[0], values[1])
    if len(values) == 1:
        return values[0], values[0]
    return None, None


def _entry_zone_text(item: dict[str, Any], low: float | None = None, high: float | None = None) -> str:
    if item.get("entry_zone"):
        return str(item.get("entry_zone"))
    if low is not None and high is not None:
        return f"${low:.2f} - ${high:.2f}"
    return "n/a"


def _current_rr(item: dict[str, Any], *, current: float | None, target: float | None, invalidation: float | None) -> float | None:
    for key in ("rr_from_current_price_to_target_2", "reward_risk_from_current", "current_price_rr_to_target_2"):
        parsed = _parse_rr(item.get(key))
        if parsed is not None:
            return parsed
    if current is None or target is None or invalidation is None:
        return None
    risk = current - invalidation
    reward = target - current
    if risk <= 0 or reward <= 0:
        return None
    return reward / risk


def _planned_rr(item: dict[str, Any]) -> float | None:
    for key in (
        "reward_risk_from_entry",
        "reward_risk_target_2",
        "reward_risk",
        "reward_risk_from_planned_entry",
        "rr_from_entry_to_target_2",
    ):
        parsed = _parse_rr(item.get(key))
        if parsed is not None:
            return parsed
    entry_low, entry_high = _entry_zone(item)
    target = _number(item.get("target_2"))
    invalidation = _number(item.get("invalidation_level") or item.get("invalidation"))
    if entry_low is None or entry_high is None or target is None or invalidation is None:
        return None
    entry_mid = (entry_low + entry_high) / 2.0
    risk = entry_mid - invalidation
    reward = target - entry_mid
    if risk <= 0 or reward <= 0:
        return None
    return reward / risk


def _parse_rr(value: Any) -> float | None:
    if isinstance(value, (int, float)):
        return float(value)
    if value is None:
        return None
    match = re.search(r"(-?\d+(?:\.\d+)?)", str(value))
    return float(match.group(1)) if match else None


def _number(value: Any) -> float | None:
    if isinstance(value, (int, float)):
        return float(value)
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.lower() in {"n/a", "na", "none", "unknown"}:
        return None
    text = text.replace("$", "").replace(",", "")
    try:
        return float(text)
    except ValueError:
        return None


def _bad_atr(value: Any) -> bool:
    text = str(value or "").lower()
    if not text or text == "unknown":
        return True
    bad_markers = ["target too stretched", "invalid", "missing", "too stretched"]
    return any(marker in text for marker in bad_markers)


def _atr_blocker(value: Any) -> str:
    text = str(value or "").lower()
    if not text or text == "unknown":
        return "atr_check_not_ready"
    if "target too stretched" in text or "too stretched" in text:
        return "target_too_stretched"
    if "invalid" in text or "missing" in text:
        return "Not Ready - Invalid Plan"
    return ""


def _volume_ok(value: Any) -> bool:
    text = str(value or "").lower()
    if not text or text == "unknown":
        return False
    return any(marker in text for marker in ["positive", "strong", "accumulation"])


def _freshness_is_stale(item: dict[str, Any]) -> bool:
    text = " ".join(str(item.get(key) or "") for key in ("price_freshness", "data_freshness", "freshness_status")).lower()
    return "stale" in text and "fresh" not in text


def _atr_from_plan(item: dict[str, Any]) -> float | None:
    low, high = _entry_zone(item)
    if low is None or high is None:
        return None
    width = abs(high - low)
    if width <= 0:
        return None
    return width * 2.0


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _render_diagnostics_html(payload: dict[str, Any], *, title: str = "Ready-to-Enter Gate Diagnostics") -> str:
    rows = []
    for item in payload.get("diagnostics", []):
        rows.append(
            "<tr>"
            f"<td>{escape(str(item.get('section') or ''))}</td>"
            f"<td>{escape(str(item.get('rank_before_gate') or ''))}</td>"
            f"<td><strong>{escape(str(item.get('ticker') or ''))}</strong><br>{escape(str(item.get('company_name') or ''))}</td>"
            f"<td>{escape(str(item.get('actionability_status') or item.get('ready_to_enter_status') or ''))}</td>"
            f"<td>{escape(', '.join(str(v) for v in item.get('actionability_blockers') or item.get('blockers', [])))}</td>"
            f"<td>{escape(str(item.get('next_action_condition') or item.get('needed_condition') or ''))}</td>"
            f"<td>{escape(str(item.get('current_price') or ''))}</td>"
            f"<td>{escape(str(item.get('current_rr') or ''))}</td>"
            "</tr>"
        )
    diagnostic_rows = "".join(rows) or '<tr><td colspan="8">No rejected candidates.</td></tr>'
    return (
        f"<!doctype html><html><head><meta charset=\"utf-8\"><title>{PRODUCT_BRAND} {escape(title)}</title>"
        f"<link rel=\"icon\" href=\"{favicon_data_uri()}\">"
        "<style>body{font-family:Arial,sans-serif;background:#f6f8fb;color:#111827;padding:24px}main{max-width:1100px;margin:auto;background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:18px}table{width:100%;border-collapse:collapse}th,td{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left;vertical-align:top}th{background:#f8fafc}</style>"
        "</head><body><main>"
        f"<div style=\"text-align:center\">{data_uri_img_tag('icon_mark', width=56)}<h1>{PRODUCT_BRAND} {escape(title)}</h1></div>"
        f"<p>Excluded candidates: {payload.get('diagnostic_count', 0)}. Provider calls: 0. FMP calls: 0.</p>"
        "<table><thead><tr><th>Section</th><th>Rank</th><th>Candidate</th><th>Status</th><th>Blockers</th><th>Needed condition</th><th>Current</th><th>Current R/R</th></tr></thead>"
        f"<tbody>{diagnostic_rows}</tbody></table>"
        "</main></body></html>"
    )


def _render_count_status_html(payload: dict[str, Any], *, title: str = "Ready Count Status") -> str:
    rows = []
    for item in payload.get("sections", []):
        rows.append(
            "<tr>"
            f"<td>{escape(str(item.get('section') or ''))}</td>"
            f"<td>{escape(str(item.get('requested_count') or 0))}</td>"
            f"<td>{escape(str(item.get('found_count') or 0))}</td>"
            f"<td>{escape('passed' if item.get('passed') else 'blocked')}</td>"
            f"<td>{escape(', '.join(str(t) for t in item.get('selected_tickers', [])))}</td>"
            f"<td>{escape(str(item.get('diagnostics_path') or ''))}</td>"
            "</tr>"
        )
    body = "".join(rows) or '<tr><td colspan="6">No section status rows.</td></tr>'
    errors = "".join(f"<li>{escape(str(item))}</li>" for item in payload.get("errors", [])) or "<li>None.</li>"
    return (
        f"<!doctype html><html><head><meta charset=\"utf-8\"><title>{PRODUCT_BRAND} {escape(title)}</title>"
        f"<link rel=\"icon\" href=\"{favicon_data_uri()}\">"
        "<style>body{font-family:Arial,sans-serif;background:#f6f8fb;color:#111827;padding:24px}main{max-width:1000px;margin:auto;background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:18px}table{width:100%;border-collapse:collapse}th,td{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left;vertical-align:top}th{background:#f8fafc}</style>"
        "</head><body><main>"
        f"<div style=\"text-align:center\">{data_uri_img_tag('icon_mark', width=56)}<h1>{PRODUCT_BRAND} {escape(title)}</h1></div>"
        f"<p>Status: <strong>{escape(str(payload.get('status')))}</strong></p>"
        "<table><thead><tr><th>Section</th><th>Requested</th><th>Found</th><th>Status</th><th>Selected</th><th>Diagnostics</th></tr></thead>"
        f"<tbody>{body}</tbody></table><h2>Errors</h2><ul>{errors}</ul>"
        "</main></body></html>"
    )
