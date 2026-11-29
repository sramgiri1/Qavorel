"""Calibration report orchestration and writers."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import resolve_path
from .calibration_config import load_calibration_config
from .candidate_diagnostics import build_candidate_diagnostics
from .calibration_types import CalibrationError, CalibrationRunResult
from .quality_review import build_quality_review
from .report_diagnostics import CALIBRATION_DISCLAIMER, build_report_diagnostics, contains_banned_language
from .risk_diagnostics import build_risk_diagnostics
from .sector_diagnostics import build_sector_diagnostics
from .universe_diagnostics import build_universe_diagnostics
from .weight_diagnostics import build_weight_suggestions


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def run_calibration(config_path: str | Path | None = None) -> CalibrationRunResult:
    config = load_calibration_config(config_path)
    inputs = config.get("input_files", {})
    generated_at = utc_now()
    latest_report = _read_json(inputs.get("latest_report_json"), {})
    top_candidates = _read_json(inputs.get("brain_v2_top_25_json"), None)
    if not top_candidates:
        top_candidates = _read_json(inputs.get("top_25_json"), [])
    run_log = _read_json(inputs.get("run_log_json"), {})
    brain_config = _read_json(inputs.get("brain_config_json"), {})
    candidate_diagnostics = build_candidate_diagnostics(top_candidates, config)
    quality_review = build_quality_review(candidate_diagnostics)
    universe_diagnostics = build_universe_diagnostics(config, latest_report, run_log)
    weight_suggestions = build_weight_suggestions(top_candidates, brain_config, quality_review)
    sector_diagnostics = build_sector_diagnostics(top_candidates, config)
    risk_diagnostics = build_risk_diagnostics(top_candidates, config)
    report_diagnostics = build_report_diagnostics(config)
    output_dir = _output_dir()
    result = CalibrationRunResult(
        generated_at=generated_at,
        calibration_name=config.get("calibration_name", "alphahunter_m5_quality_calibration"),
        quality_review=quality_review,
        candidate_diagnostics=[item.to_dict() for item in candidate_diagnostics],
        universe_diagnostics=[item.to_dict() for item in universe_diagnostics],
        weight_suggestions=[item.to_dict() for item in weight_suggestions],
        sector_diagnostics=sector_diagnostics,
        risk_diagnostics=risk_diagnostics,
        report_diagnostics=[item.to_dict() for item in report_diagnostics],
        output_paths={},
    )
    paths = write_calibration_outputs(result, output_dir)
    result.output_paths = {key: str(value) for key, value in paths.items()}
    update_run_log(inputs.get("run_log_json"), "success", result.output_paths, None)
    return result


def write_calibration_outputs(result: CalibrationRunResult, output_dir: Path) -> dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    payload = result.to_dict()
    paths = {
        "latest_calibration_report_json": output_dir / "latest_calibration_report.json",
        "latest_calibration_report_markdown": output_dir / "latest_calibration_report.md",
        "candidate_diagnostics": output_dir / "candidate_diagnostics.json",
        "universe_cleanup_suggestions": output_dir / "universe_cleanup_suggestions.json",
        "universe_cleanup_suggestions_markdown": output_dir / "universe_cleanup_suggestions.md",
        "weight_suggestions": output_dir / "weight_suggestions.json",
        "weight_suggestions_markdown": output_dir / "weight_suggestions.md",
        "risk_diagnostics": output_dir / "risk_diagnostics.json",
        "risk_diagnostics_markdown": output_dir / "risk_diagnostics.md",
        "sector_diagnostics": output_dir / "sector_diagnostics.json",
        "sector_diagnostics_markdown": output_dir / "sector_diagnostics.md",
        "report_diagnostics": output_dir / "report_diagnostics.json",
        "report_diagnostics_markdown": output_dir / "report_diagnostics.md",
    }
    _write_json(paths["latest_calibration_report_json"], payload)
    markdown = render_calibration_markdown(payload)
    if contains_banned_language(markdown):
        raise ValueError("calibration report contains blocked language outside the required disclaimer")
    paths["latest_calibration_report_markdown"].write_text(markdown, encoding="utf-8")
    _write_json(paths["candidate_diagnostics"], payload["candidate_diagnostics"])
    _write_json(paths["universe_cleanup_suggestions"], payload["universe_diagnostics"])
    _write_md(paths["universe_cleanup_suggestions_markdown"], "Universe Cleanup Suggestions", payload["universe_diagnostics"])
    _write_json(paths["weight_suggestions"], payload["weight_suggestions"])
    _write_md(paths["weight_suggestions_markdown"], "Weight Adjustment Suggestions", payload["weight_suggestions"])
    _write_json(paths["risk_diagnostics"], payload["risk_diagnostics"])
    _write_md(paths["risk_diagnostics_markdown"], "Risk Diagnostics", payload["risk_diagnostics"].get("metrics", []))
    _write_json(paths["sector_diagnostics"], payload["sector_diagnostics"])
    _write_md(paths["sector_diagnostics_markdown"], "Sector Diagnostics", payload["sector_diagnostics"].get("sector_diagnostics", []))
    _write_json(paths["report_diagnostics"], payload["report_diagnostics"])
    _write_md(paths["report_diagnostics_markdown"], "Report Diagnostics", payload["report_diagnostics"])
    return paths


def render_calibration_markdown(payload: dict[str, Any]) -> str:
    quality = payload.get("quality_review", {})
    likely_false = [item for item in payload.get("candidate_diagnostics", []) if item.get("quality_status") == "likely_false_positive"]
    high_risk = [item for item in payload.get("candidate_diagnostics", []) if item.get("quality_status") == "high_risk"]
    low_confidence = [item for item in payload.get("candidate_diagnostics", []) if (item.get("confidence") or 0) < 0.65]
    lines = [
        "# AlphaHunter Calibration Report",
        "",
        "## Calibration Summary",
        "",
        f"- Generated at: {payload.get('generated_at')}",
        f"- Calibration name: {payload.get('calibration_name')}",
        "",
        "## Overall Quality Grade",
        "",
        f"- Grade: {quality.get('quality_grade')}",
        f"- Average confidence: {quality.get('average_confidence')}",
        f"- Likely false positives: {quality.get('likely_false_positive_count')}",
        f"- Low-quality data candidates: {quality.get('low_quality_data_count')}",
        "",
        "## Top 25 Quality Review",
        "",
        f"- Strong candidates: {quality.get('strong_candidate_count')}",
        f"- Reasonable candidates: {quality.get('reasonable_candidate_count')}",
        f"- Needs review: {quality.get('needs_review_count')}",
        "",
        "## Strong Candidates",
        "",
        *_candidate_lines(payload, "strong_candidate"),
        "",
        "## Likely False Positives",
        "",
        *_simple_candidate_lines(likely_false),
        "",
        "## High-Risk Candidates",
        "",
        *_simple_candidate_lines(high_risk),
        "",
        "## Low-Confidence Candidates",
        "",
        *_simple_candidate_lines(low_confidence),
        "",
        "## Provider/Data Quality Issues",
        "",
        f"- Provider conflict candidates: {quality.get('provider_conflict_count')}",
        f"- Missing fundamentals candidates: {quality.get('missing_fundamentals_count')}",
        f"- Low liquidity candidates: {quality.get('low_liquidity_count')}",
        "",
        "## Sector Concentration",
        "",
        *_diagnostic_lines(payload.get("sector_diagnostics", {}).get("warnings", [])),
        "",
        "## Universe Cleanup Suggestions",
        "",
        *_simple_rows(payload.get("universe_diagnostics", []), "ticker", "reason"),
        "",
        "## Weight Adjustment Suggestions",
        "",
        *_simple_rows(payload.get("weight_suggestions", []), "component", "reason"),
        "",
        "## Report Quality Checklist",
        "",
        *_simple_rows(payload.get("report_diagnostics", []), "check_name", "message"),
        "",
        "## Recommended Manual Actions",
        "",
        "- Review likely false positives before relying on the nightly ranking workflow.",
        "- Review weight suggestions manually; no changes were applied automatically.",
        "- Review universe cleanup suggestions manually; the seed file was not modified.",
        "",
        "## Disclaimer",
        "",
        CALIBRATION_DISCLAIMER,
        "",
    ]
    return "\n".join(lines)


def write_calibration_error(config_path: str | Path | None, error: Exception) -> Path:
    output_dir = _output_dir()
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / "latest_calibration_report.json"
    payload = {
        "generated_at": utc_now(),
        "status": "failed",
        "errors": [CalibrationError(type(error).__name__, str(error), "calibration").to_dict()],
    }
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    try:
        config = load_calibration_config(config_path)
        update_run_log(config.get("input_files", {}).get("run_log_json"), "failed", {"latest_calibration_report_json": str(path)}, str(error))
    except Exception:
        pass
    return path


def update_run_log(run_log_path: str | Path | None, status: str, paths: dict[str, str], error: str | None) -> None:
    if not run_log_path:
        return
    path = resolve_path(run_log_path)
    if not path.exists():
        return
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        payload = {}
    payload["calibration"] = {
        "status": status,
        "output_paths": paths,
        "error": error,
    }
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _read_json(path_value: str | Path | None, default: Any) -> Any:
    if not path_value:
        return default
    path = resolve_path(path_value)
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return default


def _output_dir() -> Path:
    directory = resolve_path("projects/alphahunter/output/nightly/calibration")
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _write_md(path: Path, title: str, rows: Any) -> None:
    lines = [f"# {title}", ""]
    if isinstance(rows, list) and rows:
        for row in rows:
            lines.append(f"- {json.dumps(row, sort_keys=True)}")
    elif rows:
        lines.append(json.dumps(rows, indent=2, sort_keys=True))
    else:
        lines.append("- None.")
    lines.extend(["", CALIBRATION_DISCLAIMER, ""])
    path.write_text("\n".join(lines), encoding="utf-8")


def _candidate_lines(payload: dict[str, Any], status: str) -> list[str]:
    rows = [item for item in payload.get("candidate_diagnostics", []) if item.get("quality_status") == status]
    return _simple_candidate_lines(rows)


def _simple_candidate_lines(rows: list[dict[str, Any]]) -> list[str]:
    if not rows:
        return ["- None flagged."]
    return [f"- {item.get('ticker')}: {item.get('quality_status')} ({', '.join(item.get('diagnostic_notes', [])) or 'no notes'})" for item in rows]


def _diagnostic_lines(rows: list[Any]) -> list[str]:
    return [f"- {row}" for row in rows] if rows else ["- None flagged."]


def _simple_rows(rows: list[dict[str, Any]], left_key: str, right_key: str) -> list[str]:
    if not rows:
        return ["- None."]
    return [f"- {item.get(left_key)}: {item.get(right_key)}" for item in rows[:20]]

