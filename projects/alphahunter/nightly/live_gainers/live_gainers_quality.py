"""Quality checks for live gainer discovery outputs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from projects.alphahunter.nightly.config import resolve_path


def run_live_gainers_quality(*, output_dir: str = "projects/alphahunter/output/nightly/live_gainers") -> dict[str, Any]:
    out = resolve_path(output_dir)
    summary = _read_json(out / "latest_gainer_discovery_summary.json")
    diagnostics = _read_json(out / "latest_gainer_diagnostics.json")
    errors: list[str] = []
    warnings: list[str] = []
    if not summary:
        errors.append("live gainer discovery summary missing")
    if not diagnostics:
        errors.append("live gainer diagnostics missing")
    if summary and not summary.get("discovery_attempted"):
        errors.append("live gainer discovery was not attempted")
    if summary and int(summary.get("symbols_considered") or 0) < int(summary.get("minimum_symbols_expected") or 1):
        errors.append("live gainer candidate pool considered fewer than configured minimum symbols")
    if summary and summary.get("provider_budget_exhausted"):
        warnings.append("provider budget prevented full live gainer discovery")
    payload = {"status": "failed" if errors else "passed_with_warnings" if warnings else "passed", "errors": errors, "warnings": warnings}
    path = out / "latest_gainer_discovery_quality.html"
    path.write_text(f"<html><body><h1>Live Gainer Quality: {payload['status']}</h1><pre>{json.dumps(payload, indent=2)}</pre></body></html>", encoding="utf-8")
    return payload


def _read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}
