"""Report writers for M6 outcome tracking."""

from __future__ import annotations

import json
import re
from pathlib import Path
from statistics import median
from typing import Any

from ..config import resolve_path


OUTCOME_DISCLAIMER = (
    "This outcome report tracks historical scanner candidates for research workflow improvement only. "
    "It is not investment advice and does not recommend buying, selling, or holding any security. "
    "Historical outcomes do not guarantee future performance."
)

BANNED_PATTERNS = [
    r"\bbuy\b",
    r"\bsell\b",
    r"profit\s+guaranteed",
    r"will\s+outperform",
    r"sure\s+thing",
    r"\bskyrocket\b",
    r"next\s+nvidia",
    r"next\s+sandisk",
]


def build_outcome_summary(outcome_records: list[dict[str, Any]], new_selections: list[dict[str, Any]], generated_at: str, tracker_name: str) -> dict[str, Any]:
    outcomes = [record.get("outcome") or {} for record in outcome_records]
    returns = _values(outcome.get("current_return") for outcome in outcomes)
    gains = _values(outcome.get("max_gain_since_selection") for outcome in outcomes)
    drawdowns = _values(outcome.get("max_drawdown_since_selection") for outcome in outcomes)
    completed_windows: dict[str, int] = {}
    pending_windows: dict[str, int] = {}
    for window_name in ["one_day", "one_week", "one_month", "three_months"]:
        completed_windows[window_name] = sum(1 for outcome in outcomes if (outcome.get("outcome_windows") or {}).get(window_name, {}).get("status") == "complete")
        pending_windows[window_name] = sum(1 for outcome in outcomes if (outcome.get("outcome_windows") or {}).get(window_name, {}).get("status") == "pending")
    return {
        "generated_at": generated_at,
        "tracker_name": tracker_name,
        "tracked_candidate_count": len(outcomes),
        "active_candidate_count": sum(1 for outcome in outcomes if outcome.get("status") in {"active", "partially_matured"}),
        "matured_candidate_count": sum(1 for outcome in outcomes if outcome.get("status") == "matured"),
        "new_selections_today": len(new_selections),
        "pending_windows": pending_windows,
        "completed_windows": completed_windows,
        "average_current_return": _avg(returns),
        "median_current_return": median(returns) if returns else None,
        "average_max_gain": _avg(gains),
        "average_max_drawdown": _avg(drawdowns),
        "best_current_candidate": _best(outcomes),
        "weakest_current_candidate": _weakest(outcomes),
        "one_day_summary": _window_summary(outcomes, "one_day"),
        "one_week_summary": _window_summary(outcomes, "one_week"),
        "one_month_summary": _window_summary(outcomes, "one_month"),
        "three_month_summary": _window_summary(outcomes, "three_months"),
        "warnings": [],
        "errors": [],
    }


def write_outcome_outputs(
    result_payload: dict[str, Any],
    config: dict[str, Any],
) -> dict[str, str]:
    output = config["output"]
    output_dir = resolve_path(output["outcome_dir"])
    history_dir = output_dir / "history"
    output_dir.mkdir(parents=True, exist_ok=True)
    history_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "latest_outcome_report_json": resolve_path(output["latest_outcome_report_json"]),
        "latest_outcome_report_md": resolve_path(output["latest_outcome_report_md"]),
        "latest_outcome_summary_json": resolve_path(output["latest_outcome_summary_json"]),
        "signal_attribution_summary": output_dir / "signal_attribution_summary.json",
        "risk_outcome_summary": output_dir / "risk_outcome_summary.json",
        "tailwind_outcome_summary": output_dir / "tailwind_outcome_summary.json",
        "outcome_history_snapshot": history_dir / f"{result_payload['generated_at'][:10]}_outcome_snapshot.json",
    }
    _write_json(paths["latest_outcome_report_json"], result_payload)
    _write_json(paths["latest_outcome_summary_json"], result_payload["summary"])
    _write_json(paths["signal_attribution_summary"], result_payload["signal_attribution"])
    _write_json(paths["risk_outcome_summary"], result_payload["risk_outcome_summary"])
    _write_json(paths["tailwind_outcome_summary"], result_payload["tailwind_outcome_summary"])
    _write_json(paths["outcome_history_snapshot"], result_payload)
    markdown = render_outcome_markdown(result_payload)
    if contains_banned_language(markdown):
        raise ValueError("outcome report contains blocked language outside the required disclaimer")
    paths["latest_outcome_report_md"].write_text(markdown, encoding="utf-8")
    return {key: str(path) for key, path in paths.items()}


def render_outcome_markdown(payload: dict[str, Any]) -> str:
    summary = payload.get("summary", {})
    outcomes = [record.get("outcome") or {} for record in payload.get("candidate_outcomes", [])]
    new = payload.get("new_selections", [])
    lines = [
        "# AlphaHunter Outcome Tracking Report",
        "",
        "## Outcome Tracking Summary",
        "",
        f"- Generated at: {payload.get('generated_at')}",
        f"- Tracked candidates: {summary.get('tracked_candidate_count', 0)}",
        f"- New selections recorded today: {summary.get('new_selections_today', 0)}",
        f"- Average current return: {_pct(summary.get('average_current_return'))}",
        f"- Median current return: {_pct(summary.get('median_current_return'))}",
        f"- Average max gain: {_pct(summary.get('average_max_gain'))}",
        f"- Average max drawdown: {_pct(summary.get('average_max_drawdown'))}",
        "",
        "## New Selections Recorded Today",
        "",
        *_selection_lines(new),
        "",
        "## Current Active Tracked Candidates",
        "",
        *_outcome_lines([item for item in outcomes if item.get("status") in {"active", "partially_matured"}], "current_return"),
        "",
        "## Matured 1-Day Outcomes",
        "",
        *_window_lines(outcomes, "one_day"),
        "",
        "## Matured 1-Week Outcomes",
        "",
        *_window_lines(outcomes, "one_week"),
        "",
        "## Matured 1-Month Outcomes",
        "",
        *_window_lines(outcomes, "one_month"),
        "",
        "## Matured 3-Month Outcomes",
        "",
        *_window_lines(outcomes, "three_months"),
        "",
        "## Best Current Outcomes",
        "",
        *_outcome_lines(sorted(_with_return(outcomes), key=lambda item: item["current_return"], reverse=True)[:10], "current_return"),
        "",
        "## Weakest Current Outcomes",
        "",
        *_outcome_lines(sorted(_with_return(outcomes), key=lambda item: item["current_return"])[:10], "current_return"),
        "",
        "## Biggest Max Gains",
        "",
        *_outcome_lines(sorted([item for item in outcomes if isinstance(item.get("max_gain_since_selection"), (int, float))], key=lambda item: item["max_gain_since_selection"], reverse=True)[:10], "max_gain_since_selection"),
        "",
        "## Biggest Drawdowns",
        "",
        *_outcome_lines(sorted([item for item in outcomes if isinstance(item.get("max_drawdown_since_selection"), (int, float))], key=lambda item: item["max_drawdown_since_selection"])[:10], "max_drawdown_since_selection"),
        "",
        "## Cohort Summary",
        "",
        *_json_lines(payload.get("cohort_summary", {}).get("cohorts", [])[:5]),
        "",
        "## Signal Attribution Summary",
        "",
        *_json_lines(payload.get("signal_attribution", {}).get("groups", [])[:10]),
        "",
        "## Risk Flag Outcome Summary",
        "",
        *_json_lines(payload.get("risk_outcome_summary", {}).get("risk_flags", [])[:10]),
        "",
        "## Tailwind Outcome Summary",
        "",
        *_json_lines(payload.get("tailwind_outcome_summary", {}).get("tailwinds", [])[:10]),
        "",
        "## Pending Outcome Windows",
        "",
        f"- Pending windows: {json.dumps(summary.get('pending_windows', {}), sort_keys=True)}",
        "",
        "## Data Quality / Missing Price Issues",
        "",
        *_issue_lines(outcomes),
        "",
        "## Disclaimer",
        "",
        OUTCOME_DISCLAIMER,
        "",
    ]
    return "\n".join(lines)


def append_summary_to_nightly_report(report_path: str | Path, summary: dict[str, Any], full_report_path: str | Path) -> None:
    path = resolve_path(report_path)
    if not path.exists():
        return
    text = path.read_text(encoding="utf-8")
    section = "\n".join([
        "## Historical Outcome Tracking",
        "",
        f"- Tracked candidate count: {summary.get('tracked_candidate_count', 0)}",
        f"- New selections recorded today: {summary.get('new_selections_today', 0)}",
        f"- Matured 1-day outcomes: {summary.get('completed_windows', {}).get('one_day', 0)}",
        f"- Matured 1-week outcomes: {summary.get('completed_windows', {}).get('one_week', 0)}",
        f"- Average current return: {_pct(summary.get('average_current_return'))}",
        f"- Best current tracked candidate: {_candidate_summary(summary.get('best_current_candidate'))}",
        f"- Weakest current tracked candidate: {_candidate_summary(summary.get('weakest_current_candidate'))}",
        f"- Pending outcomes: {sum((summary.get('pending_windows') or {}).values())}",
        f"- Full outcome report: {full_report_path}",
        "",
    ])
    if "## Historical Outcome Tracking" in text:
        return
    marker = "## Disclaimer"
    text = text.replace(marker, section + marker) if marker in text else text + "\n\n" + section
    path.write_text(text, encoding="utf-8")


def contains_banned_language(text: str) -> bool:
    cleaned = text.replace(OUTCOME_DISCLAIMER, "").lower()
    return any(re.search(pattern, cleaned, flags=re.IGNORECASE) for pattern in BANNED_PATTERNS)


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _values(values: Any) -> list[float]:
    return [float(value) for value in values if isinstance(value, (int, float))]


def _avg(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def _best(outcomes: list[dict[str, Any]]) -> dict[str, Any] | None:
    valid = _with_return(outcomes)
    if not valid:
        return None
    item = max(valid, key=lambda outcome: outcome["current_return"])
    return {"ticker": item.get("ticker"), "return": item.get("current_return")}


def _weakest(outcomes: list[dict[str, Any]]) -> dict[str, Any] | None:
    valid = _with_return(outcomes)
    if not valid:
        return None
    item = min(valid, key=lambda outcome: outcome["current_return"])
    return {"ticker": item.get("ticker"), "return": item.get("current_return")}


def _with_return(outcomes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [item for item in outcomes if isinstance(item.get("current_return"), (int, float))]


def _window_summary(outcomes: list[dict[str, Any]], window_name: str) -> dict[str, Any]:
    completed = [(outcome.get("outcome_windows") or {}).get(window_name, {}) for outcome in outcomes]
    returns = _values(window.get("return_value") for window in completed if window.get("status") == "complete")
    return {"completed_count": len(returns), "average_return": _avg(returns), "median_return": median(returns) if returns else None}


def _selection_lines(selections: list[dict[str, Any]]) -> list[str]:
    if not selections:
        return ["- None recorded in this run."]
    return [f"- {item.get('ticker')}: rank {item.get('selection_rank')}, Brain v2 {_number(item.get('brain_v2_score'))}, selection price {_money(item.get('selection_price'))}" for item in selections[:25]]


def _outcome_lines(outcomes: list[dict[str, Any]], field: str) -> list[str]:
    if not outcomes:
        return ["- None available."]
    return [f"- {item.get('ticker')}: {field} {_pct(item.get(field))}, status {item.get('status')}" for item in outcomes[:10]]


def _window_lines(outcomes: list[dict[str, Any]], window_name: str) -> list[str]:
    complete = [item for item in outcomes if (item.get("outcome_windows") or {}).get(window_name, {}).get("status") == "complete"]
    if not complete:
        return ["- No completed outcomes yet."]
    return [f"- {item.get('ticker')}: {_pct((item.get('outcome_windows') or {}).get(window_name, {}).get('return_value'))}" for item in complete[:10]]


def _json_lines(rows: list[dict[str, Any]]) -> list[str]:
    if not rows:
        return ["- No summary rows available."]
    return [f"- {json.dumps(row, sort_keys=True)}" for row in rows]


def _issue_lines(outcomes: list[dict[str, Any]]) -> list[str]:
    issues = [item for item in outcomes if item.get("warnings") or item.get("errors")]
    if not issues:
        return ["- No missing price issues flagged."]
    return [f"- {item.get('ticker')}: warnings={item.get('warnings', [])}, errors={item.get('errors', [])}" for item in issues[:20]]


def _pct(value: Any) -> str:
    return "n/a" if not isinstance(value, (int, float)) else f"{value * 100:.2f}%"


def _number(value: Any) -> str:
    return "n/a" if not isinstance(value, (int, float)) else f"{value:.2f}"


def _money(value: Any) -> str:
    return "n/a" if not isinstance(value, (int, float)) else f"${value:,.2f}"


def _candidate_summary(value: dict[str, Any] | None) -> str:
    if not value:
        return "n/a"
    return f"{value.get('ticker')} ({_pct(value.get('return'))})"
