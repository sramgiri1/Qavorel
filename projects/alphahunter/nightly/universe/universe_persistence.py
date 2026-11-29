"""Persistence for M9 universe outputs."""

from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import resolve_path
from .universe_report import contains_banned_language, render_universe_report


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def write_universe_outputs(payload: dict[str, Any], config: dict[str, Any]) -> dict[str, str]:
    output = config["output"]
    paths = {
        "final_universe_csv": resolve_path(output["final_universe_csv"]),
        "final_compat_universe_csv": resolve_path(output.get("final_compat_universe_csv", str(resolve_path(output["universe_dir"]) / "final_universe_compat.csv"))),
        "final_universe_json": resolve_path(output["final_universe_json"]),
        "eligible_universe_csv": resolve_path(output["eligible_universe_csv"]),
        "excluded_universe_json": resolve_path(output["excluded_universe_json"]),
        "universe_summary_json": resolve_path(output["universe_summary_json"]),
        "universe_report_md": resolve_path(output["universe_report_md"]),
        "enriched_candidates_json": resolve_path(output.get("enriched_candidates_json", str(resolve_path(output["universe_dir"]) / "enriched_candidates.json"))),
    }
    for path in paths.values():
        path.parent.mkdir(parents=True, exist_ok=True)
    eligible = payload.get("eligible", [])
    excluded = payload.get("excluded", [])
    _write_csv(paths["final_universe_csv"], eligible, ["ticker", "company_name", "sector", "industry", "market_cap", "latest_price", "average_dollar_volume_30d", "provider_quality_band", "source", "notes"])
    _write_csv(paths["eligible_universe_csv"], eligible, ["ticker", "company_name", "sector", "industry", "market_cap", "latest_price", "average_dollar_volume_30d", "provider_quality_band", "source", "notes"])
    _write_csv(paths["final_compat_universe_csv"], [{"ticker": item.get("ticker"), "name_optional": item.get("company_name", "")} for item in eligible], ["ticker", "name_optional"])
    _write_json(paths["final_universe_json"], eligible)
    _write_json(paths["excluded_universe_json"], excluded)
    _write_json(paths["universe_summary_json"], payload.get("summary", {}))
    _write_json(paths["enriched_candidates_json"], payload.get("enriched", []))
    exclusions_dir = resolve_path(output["universe_dir"]) / "exclusions"
    exclusions_dir.mkdir(parents=True, exist_ok=True)
    exclusion_json = exclusions_dir / "latest_exclusions.json"
    exclusion_md = exclusions_dir / "latest_exclusions.md"
    _write_json(exclusion_json, excluded)
    exclusion_md.write_text(_render_exclusions(excluded), encoding="utf-8")
    paths["latest_exclusions_json"] = exclusion_json
    paths["latest_exclusions_md"] = exclusion_md
    history_dir = resolve_path(output["universe_dir"]) / "history"
    history_dir.mkdir(parents=True, exist_ok=True)
    history_path = history_dir / f"{payload['generated_at'][:10]}_universe.json"
    _write_json(history_path, payload)
    paths["universe_history_snapshot"] = history_path
    report = render_universe_report(payload)
    if contains_banned_language(report):
        raise ValueError("universe report contains blocked language outside the required disclaimer")
    paths["universe_report_md"].write_text(report, encoding="utf-8")
    return {key: str(path) for key, path in paths.items()}


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in fieldnames})


def _render_exclusions(exclusions: list[dict[str, Any]]) -> str:
    lines = ["# AlphaHunter Universe Exclusions", ""]
    if not exclusions:
        lines.append("- none")
    for item in exclusions[:200]:
        lines.append(f"- {item.get('ticker')}: {item.get('reason_code')} - {item.get('reason')}")
    return "\n".join(lines) + "\n"

