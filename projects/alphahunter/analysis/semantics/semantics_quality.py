"""Quality checks for global decision semantics."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .semantics_renderer import render_quality_html

OUT = Path("projects/alphahunter/output/analysis/semantics")


def quality_payload(semantics: dict[str, Any], *, polished_text: str = "") -> dict[str, Any]:
    failures: list[str] = []
    warnings: list[str] = list(semantics.get("warnings", []))
    if not semantics.get("trend_view") or not semantics.get("trade_action") or not semantics.get("execution_readiness"):
        failures.append("trend_action_readiness_not_separated")
    rr = semantics.get("reward_risk_framework", {})
    if rr.get("displayed_rr") is not None and not rr.get("displayed_rr_basis"):
        failures.append("rr_without_stop_type")
    stops = semantics.get("stop_framework", {})
    tactical = stops.get("tactical_stop", {})
    structural = stops.get("structural_invalidation", {})
    if structural.get("level") and structural.get("valid_for_execution"):
        failures.append("structural_invalidation_marked_execution_valid")
    if rr.get("displayed_rr_basis") == "structural_invalidation" and tactical.get("valid_for_execution"):
        failures.append("structural_rr_used_despite_tactical_stop")
    event = semantics.get("event_reaction", {})
    if event.get("post_event_risk_label") in {"elevated", "severe", "unavailable"} and str(semantics.get("news_reaction_state") or "").lower() in {"passed", "clear"}:
        failures.append("news_passed_despite_post_event_reaction_risk")
    if polished_text and _false_precision(polished_text):
        failures.append("false_precision_in_polished_output")
    if semantics.get("execution_readiness") in {"Sandbox Review Possible", "Production Preview Possible"} and not tactical.get("valid_for_execution"):
        failures.append("execution_possible_without_tactical_stop")
    if event.get("post_event_risk_label") == "unavailable":
        warnings.append("event_reaction_unavailable")
    if not semantics.get("analyst_target_context", {}).get("analyst_target_average"):
        warnings.append("analyst_targets_unavailable")
    if semantics.get("volatility_profile", {}).get("volatility_risk_label") in {"High Volatility", "Extreme Volatility"}:
        warnings.append("high_volatility")
    return {"status": "failed" if failures else "warnings" if warnings else "passed", "ticker": semantics.get("ticker"), "failures": failures, "warnings": sorted(set(warnings))}


def write_semantics_quality(semantics: dict[str, Any], *, polished_text: str = "") -> dict[str, str]:
    OUT.mkdir(parents=True, exist_ok=True)
    payload = quality_payload(semantics, polished_text=polished_text)
    json_path = OUT / "latest_semantics_quality.json"
    html_path = OUT / "latest_semantics_quality.html"
    json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    html_path.write_text(render_quality_html(payload), encoding="utf-8")
    return {"semantics_quality_json": str(json_path), "semantics_quality_html": str(html_path), "semantics_quality_status": payload["status"]}


def _false_precision(text: str) -> bool:
    return bool(re.search(r"\$\d+\.\d{3,}|\b\d+\.\d{3,}\b", text or ""))
