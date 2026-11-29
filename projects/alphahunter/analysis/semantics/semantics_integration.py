"""Integration helpers for applying decision semantics to workflows."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .decision_contract import build_decision_semantics
from .semantics_quality import write_semantics_quality
from .semantics_renderer import render_audit_html, render_semantics_html

OUT = Path("projects/alphahunter/output/analysis/semantics")


def attach_decision_semantics(
    payload: dict[str, Any],
    *,
    source_workflow: str,
    source_section: str = "",
    primary_timeframe: str = "swing",
    broker_requested: bool = False,
    config: dict[str, Any] | None = None,
    write_outputs: bool = True,
    polished_text: str = "",
) -> dict[str, Any]:
    semantics = build_decision_semantics(payload, source_workflow=source_workflow, source_section=source_section, primary_timeframe=primary_timeframe, broker_requested=broker_requested, config=config).to_dict()
    payload["decision_semantics"] = semantics
    _project_semantics_fields(payload, semantics)
    if write_outputs:
        write_semantics_outputs(semantics, polished_text=polished_text)
    return semantics


def attach_row_decision_semantics(
    row: dict[str, Any],
    *,
    source_workflow: str,
    source_section: str = "",
    primary_timeframe: str = "swing",
    broker_requested: bool = True,
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    semantics = build_decision_semantics(row, source_workflow=source_workflow, source_section=source_section, primary_timeframe=primary_timeframe, broker_requested=broker_requested, config=config).to_dict()
    row["decision_semantics"] = semantics
    _project_semantics_fields(row, semantics)
    return semantics


def write_semantics_outputs(semantics: dict[str, Any], *, polished_text: str = "") -> dict[str, str]:
    OUT.mkdir(parents=True, exist_ok=True)
    paths = {
        "decision_semantics_json": OUT / "latest_decision_semantics.json",
        "decision_semantics_html": OUT / "latest_decision_semantics.html",
        "stop_framework_audit_json": OUT / "latest_stop_framework_audit.json",
        "stop_framework_audit_html": OUT / "latest_stop_framework_audit.html",
        "event_reaction_audit_json": OUT / "latest_event_reaction_audit.json",
        "event_reaction_audit_html": OUT / "latest_event_reaction_audit.html",
    }
    paths["decision_semantics_json"].write_text(json.dumps(semantics, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    paths["decision_semantics_html"].write_text(render_semantics_html(semantics), encoding="utf-8")
    stop_payload = {"ticker": semantics.get("ticker"), "stop_framework": semantics.get("stop_framework"), "reward_risk_framework": semantics.get("reward_risk_framework"), "warnings": semantics.get("warnings", [])}
    event_payload = {"ticker": semantics.get("ticker"), "event_reaction": semantics.get("event_reaction"), "news_reaction_state": semantics.get("news_reaction_state")}
    paths["stop_framework_audit_json"].write_text(json.dumps(stop_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    paths["stop_framework_audit_html"].write_text(render_audit_html("Qavorel Stop Framework Audit", stop_payload), encoding="utf-8")
    paths["event_reaction_audit_json"].write_text(json.dumps(event_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    paths["event_reaction_audit_html"].write_text(render_audit_html("Qavorel Event Reaction Audit", event_payload), encoding="utf-8")
    quality_paths = write_semantics_quality(semantics, polished_text=polished_text)
    return {key: str(value) for key, value in paths.items()} | quality_paths


def structural_only_blocks_execution(row: dict[str, Any]) -> bool:
    semantics = row.get("decision_semantics") if isinstance(row.get("decision_semantics"), dict) else {}
    stops = semantics.get("stop_framework", {}) if isinstance(semantics, dict) else {}
    tactical = stops.get("tactical_stop", {}) if isinstance(stops.get("tactical_stop"), dict) else {}
    structural = stops.get("structural_invalidation", {}) if isinstance(stops.get("structural_invalidation"), dict) else {}
    return bool(structural.get("level") and not tactical.get("valid_for_execution"))


def _project_semantics_fields(target: dict[str, Any], semantics: dict[str, Any]) -> None:
    target["trend_view"] = semantics.get("trend_view")
    target["trade_action"] = semantics.get("trade_action")
    target["execution_readiness"] = semantics.get("execution_readiness")
    target["primary_timeframe"] = semantics.get("primary_timeframe")
    target["news_reaction_state"] = semantics.get("news_reaction_state")
    target["stop_framework"] = semantics.get("stop_framework")
    target["reward_risk_framework"] = semantics.get("reward_risk_framework")
    target["event_reaction"] = semantics.get("event_reaction")
    target["volatility_profile"] = semantics.get("volatility_profile")
    target["precision_policy"] = semantics.get("precision_policy")
