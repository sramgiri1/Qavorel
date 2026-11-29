"""Runner integration for M19F research plan cards."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import resolve_path
from .research_plan_builder import build_research_plans
from .research_plan_config import load_research_plan_config
from .research_plan_renderer import write_research_plan_outputs


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def run_research_plans(config_path: str | Path | None = None) -> dict[str, Any]:
    config = load_research_plan_config(config_path)
    payload = build_research_plans(config)
    output_paths = write_research_plan_outputs(payload, config)
    payload["output_paths"] = output_paths
    _append_to_latest_report(payload.get("summary", {}), output_paths.get("research_plans_md", ""))
    return payload


def write_research_plan_error(config_path: str | Path | None, error: Exception) -> Path:
    config = load_research_plan_config(config_path)
    path = resolve_path(config.get("output", {}).get("research_plan_summary_json", "projects/alphahunter/output/nightly/research_plans/latest_research_plan_summary.json"))
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": utc_now(),
        "enabled": True,
        "mode": config.get("mode", "local_outputs_only"),
        "provider_calls_made": 0,
        "fmp_calls_made": 0,
        "local_only_mode": True,
        "errors": [f"{type(error).__name__}: {error}"],
    }
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def _append_to_latest_report(summary: dict[str, Any], report_path: str) -> None:
    json_path = resolve_path("projects/alphahunter/output/nightly/latest_report.json")
    if json_path.exists():
        try:
            payload = json.loads(json_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            payload = {}
        payload["research_plan_summary"] = summary
        payload["research_plan_report_path"] = report_path
        json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    md_path = json_path.with_suffix(".md")
    if not md_path.exists():
        return
    section = "\n".join(
        [
            "## Research Setups",
            "",
            f"- Generated setup cards: {summary.get('plans_generated', 0)}",
            f"- Unavailable plans: {summary.get('plans_unavailable', 0)}",
            f"- Risk-review cards: {summary.get('risk_only_cards', 0)}",
            f"- Invalid geometry cards: {summary.get('invalid_plan_count', 0)}",
            "- Entry, target, and invalidation levels use saved local price history.",
            f"- Research setup report: {report_path}",
            "",
        ]
    )
    text = md_path.read_text(encoding="utf-8")
    if "## Research Setups" in text:
        text = re.sub(r"## Research Setups\n.*?(?=\n## |\Z)", section.rstrip(), text, count=1, flags=re.S)
    elif "## Research Plans" in text:
        text = re.sub(r"## Research Plans\n.*?(?=\n## |\Z)", section.rstrip(), text, count=1, flags=re.S)
    else:
        marker = "## Disclaimer"
        text = text.replace(marker, section + marker) if marker in text else text + "\n\n" + section
    md_path.write_text(text, encoding="utf-8")
